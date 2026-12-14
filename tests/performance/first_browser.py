"""Time a new service and Chrome profile through the first saved result on Apple silicon."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import ctypes
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import ExitStack
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from sample import Sample, allocated, usage
from spill import identity, service

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "tests/contract"))
from domain import close, references
from motion import vectors

clock = time.monotonic_ns
sources = (
    "performance/first_browser.py",
    "performance/sample.py",
    "performance/spill.py",
    "contract/client.py",
    "contract/domain.py",
    "contract/motion.py",
    "contract/formats.py",
)


def instruments():
    return hashlib.sha256(
        b"".join(hashlib.sha256((root / "tests" / file).read_bytes()).digest() for file in sources)
    ).hexdigest()


class ClientMemory:
    """Follow only our driver and its descendants. Never walk the system process list."""

    def __init__(self, server):
        self.server = server
        self.lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        self.peak = 0
        self.samples = 0
        self.done = threading.Event()
        self.problem = None

    def children(self, pid):
        pids = (ctypes.c_int * 128)()
        count = self.lib.proc_listchildpids(pid, pids, ctypes.sizeof(pids))
        assert count < len(pids)
        return {p for p in pids[: max(count, 0)] if p > 0}

    def __enter__(self):
        # This process launched only the service and Playwright's driver.
        (self.driver,) = self.children(os.getpid()) - {self.server}
        self.watch = threading.Thread(target=self.measure, daemon=True)
        self.watch.start()
        return self

    def measure(self):
        try:
            while not self.done.is_set():
                stack = [self.driver]
                seen = set()
                total = 0
                while stack:
                    pid = stack.pop()
                    if pid in seen:
                        continue
                    assert pid != self.server and len(seen) < 128
                    seen.add(pid)
                    task = (ctypes.c_ulonglong * 64)()
                    if self.lib.proc_pidinfo(pid, 4, 0, task, ctypes.sizeof(task)) > 0:
                        total += task[1]
                        stack.extend(self.children(pid))
                self.peak = max(self.peak, total)
                self.samples += 1
                self.done.wait(0.02)
        except Exception as exc:
            self.problem = exc

    def __exit__(self, *_):
        self.done.set()
        self.watch.join()
        if self.problem:
            raise self.problem
        assert self.peak and self.samples and self.driver in self.children(os.getpid())


def study(browser, host, code, name):
    assert re.fullmatch(r"127[.]0[.]0[.]1:[0-9]+", host)
    page = browser.new_page(viewport={"width": 1180, "height": 940}, service_workers="block")
    errors = []

    def local(route):
        url = urlsplit(route.request.url)
        if url.scheme != "http" or url.netloc != host:
            errors.append("unexpected request")
            return route.abort()
        return route.continue_()

    page.route("**/*", local)
    page.on("pageerror", lambda _: errors.append("browser error"))
    page.goto("http://" + host + "/")
    page.get_by_label("Owner code").fill(code)
    page.keyboard.press("Enter")
    expect(page.locator("#catalogue")).to_contain_text("No saved datasets")
    paired = clock()

    def press(label):
        control = page.get_by_role("button", name=label, exact=True)
        expect(control).to_be_enabled(timeout=30000)
        control.press("Enter")

    press("Open " + ("Motion" if name == "A" else "Assay") + " sample")
    press("Confirm rights and validate")
    press("Freeze version")
    missing = page.get_by_label("Missing required values")
    if name == "A":
        press("Preview selection")
        expect(page.get_by_role("alert")).to_contain_text("MISSING_REQUIRED")
        missing.select_option("complete_pairs")
    else:
        press("Preview changes")
        press("Freeze prepared version")
        page.locator("#designReview").check()
        missing.select_option("complete_cases")
    press("Preview selection")
    expect(page.locator(".counts")).to_contain_text(
        "7present6selected5used" if name == "A" else "10present9selected7used"
    )
    reviewed = clock()

    def saved(response):
        return (
            response.status == 200
            and response.request.method == "GET"
            and re.fullmatch("/api/v1/runs/[A-Za-z0-9]{26}", urlsplit(response.url).path)
        )

    with page.expect_response(saved, timeout=45000) as sent:
        press("Run analysis")
    heading = page.get_by_role("heading", name="2 m/s" if name == "A" else "B minus A", exact=True)
    expect(heading).to_be_visible(timeout=45000)
    visible = clock()
    run = sent.value.json()
    assert not errors
    return run, paired, reviewed, visible


def verify(run, name):
    result = run["result"]
    hashes = result["hashes"]
    e = result["estimates"]
    if name == "A":
        assert result["counts"] == dict(total=7, selected=6, used=5)
        assert e["slope"]["value"] == "2/1" and e["slope"]["unit"] == "m/s"
        for k in ("selected", "used", "typed", "recipe", "core"):
            assert hashes[k] == (vectors[k][0] if k in ("typed", "core") else vectors[k])
    else:
        assert result["counts"] == dict(total=10, selected=9, used=7)
        assert e["direction"] == "B minus A" and e["unit"] == "mg/L" and e["estimate"] == 2
        close([e["statistic"], e["df"], e["se"], e["p"], *e["interval"]], references["welch"])
    return hashes["core"]


def one(exe, name, trial):
    assert sys.platform == "darwin" and platform.machine() == "arm64" and usage() == (0, 0)
    build = identity(exe)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-first-") as tmp, ExitStack() as lifetime:
        library = Path(tmp) / "library"
        free = shutil.disk_usage(tmp).free
        start = clock()
        with service(library, profile="laptop", executable=exe) as (host, code, process):
            launched = clock()
            empty = allocated(library)["total"]
            with Sample(process.pid, library) as sampler:
                pw = lifetime.enter_context(sync_playwright())
                with ClientMemory(process.pid) as client:
                    browser = pw.chromium.launch(
                        channel="chrome", headless=True, args=["--disable-background-networking"]
                    )
                    lifetime.callback(browser.close)
                    opened = clock()
                    run, paired, reviewed, visible = study(browser, host, code, name)
            core = verify(run, name)
            settled = allocated(library)
            assert settled.get("scratch", 0) == 0 and process.poll() is None
        # The driver stays alive here. Only the service has been reaped.
        assert (
            process.returncode == 0
            and browser.is_connected()
            and client.driver in client.children(os.getpid())
        )
        cpu, rss = usage()
        ticks = [start, launched, opened, paired, reviewed, visible]
        phases = [b - a for a, b in zip(ticks[:-1], ticks[1:], strict=True)]
        return dict(
            **build,
            instruments=instruments(),
            trial=trial,
            workload=name,
            core=core,
            browser=browser.version,
            clientRSS=client.peak,
            clientSamples=client.samples,
            phasesNs=phases,
            answerNs=visible - start,
            empty=empty,
            saved=settled["total"] - empty,
            peak=sampler.peak,
            processHighWater=rss,
            cpuSeconds=cpu,
            free=free,
        )


def main():
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("executable", type=Path)
    cli.add_argument("--one", choices=("A", "B"))
    cli.add_argument("--trial", type=int, choices=range(31))
    args = cli.parse_args()
    exe = args.executable.resolve(strict=True)
    if args.one:
        assert args.trial is not None
        print(
            json.dumps(
                one(exe, args.one, args.trial), allow_nan=False, sort_keys=True, separators=(",", ":")
            )
        )
        return
    assert args.trial is None
    for i in range(31):
        for case in ("A", "B"):
            child = subprocess.run(
                [sys.executable, "-B", __file__, str(exe), "--one", case, "--trial", str(i)],
                capture_output=True,
                timeout=210,
            )
            if child.returncode:
                # Keep private paths, pairing data and browser traces out of measurements.
                raise SystemExit(f"Measurement failed during {case} trial {i}")
            print(child.stdout.decode("ascii").strip(), flush=True)


if __name__ == "__main__":
    main()
