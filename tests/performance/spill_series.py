"""Run the large-table study in fresh native or network-disabled Docker processes."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path

from report import spill

root = Path(__file__).resolve().parents[2]
group = Path("/sys/fs/cgroup/lite-compute-dev-spill")
docker = ["docker", "--host", "unix:///var/run/docker.sock"]


def instruments():
    names = (
        "contract/client.py",
        "contract/formats.py",
        "performance/sample.py",
        "performance/spill.py",
        "performance/spill_series.py",
        "performance/report.py",
    )
    h = hashlib.sha256()
    for name in names:
        h.update(hashlib.sha256((root / "tests" / name).read_bytes()).digest())
    return h.hexdigest()


def parent():
    """Read the dedicated parent. Never write controller settings."""
    assert int((group / "memory.high").read_text()) == 896 * 2**20
    events = (group / "memory.events.local").read_text().splitlines()
    counts = {k: int(v) for k, v in (entry.split() for entry in events)}
    assert counts["max"] == counts["oom"] == counts["oom_kill"] == 0
    return counts["high"]


def run(cmd, env):
    return subprocess.run(cmd, env=env, text=True, stdout=subprocess.PIPE, timeout=3400, check=False)


def container(tag, reclaim):
    assert sys.platform == "linux" and re.fullmatch(
        r"lite-compute-dev:[A-Za-z0-9][A-Za-z0-9_.-]{0,90}", tag
    )
    base = Path(os.environ["LC_DISPOSABLE_STORAGE"]).resolve(strict=True)
    marker = base / "synthetic-only"
    assert base.name == "lite-compute-dev" and marker.is_file() and not marker.is_symlink()
    assert not any(c in str(base) + str(root) for c in ",\n\r")
    # Use only a local image. Resolve the tag once per trial and launch by ID.
    image = subprocess.check_output(
        [*docker, "image", "inspect", "-f", "{{.Id}}", tag], text=True, timeout=30
    ).strip()
    assert re.fullmatch("sha256:[a-f0-9]{64}", image)
    evidence = dict(image=image[7:])
    name = "lite-compute-dev-spill-" + secrets.token_hex(6)
    cmd = [
        *docker,
        "run",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "--network=none",
        "--user=65532:65532",
        "--cpus=2",
        "--pids-limit=96",
        "--memory=1g",
        "--memory-swap=1g",
        "--cgroupns=private",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--read-only",
        "-e",
        "LC_SPILL_CGROUP=1",
        "-e",
        "LC_SPILL_SERIES=1",
    ]
    if reclaim:
        evidence.update(reclaimBytes=896 * 2**20, reclaimBefore=parent())
        cmd.append("--cgroup-parent=/" + group.name)
    for path in ("tests", "testdata", "web/examples"):
        cmd.extend(["--mount", f"type=bind,src={root / path},dst=/trial/{path},readonly"])
    with tempfile.TemporaryDirectory(dir=base, prefix=name + "-") as tmp:
        if os.getuid() == 0:
            os.chown(tmp, 65532, 65532)
        cmd += [
            "--mount",
            f"type=bind,src={tmp},dst=/tmp",
            "--entrypoint=/app/python/bin/python3",
            image,
            "-B",
            "/trial/tests/performance/spill.py",
            "/app/litecompute",
        ]
        try:
            result = run(cmd, os.environ)
        except (KeyboardInterrupt, subprocess.TimeoutExpired):
            subprocess.run([*docker, "stop", "-t", "5", name], timeout=30, check=False)
            raise
        if reclaim:
            evidence["reclaimEvents"] = parent()
        assert not any(Path(tmp).iterdir()), "Temporary files survived the trial"
    return result, evidence


def measure(args, i):
    evidence = dict(instruments=instruments(), trial=i, warmup=i == 0)
    if args.target.startswith("lite-compute-dev:"):
        assert not args.large
        proc, observed = container(args.target, args.reclaim)
        evidence.update(observed)
    else:
        assert not args.reclaim
        cmd = [sys.executable, "-B", str(Path(__file__).with_name("spill.py")), args.target]
        proc = run(
            cmd,
            dict(
                os.environ, LC_SPILL_CGROUP="0", LC_SPILL_SERIES="1", LC_LARGE_DRILL=str(int(args.large))
            ),
        )
    parts = [json.loads(line) for line in proc.stdout.splitlines()]
    if len(parts) != 8 or proc.returncode:
        print(json.dumps(dict(evidence, failed=True, observations=parts)), flush=True)
        raise SystemExit("Incomplete spill measurement")
    row = dict(**parts[0], **parts[-1], **evidence, events=parts[1:-1])
    print(json.dumps(row, sort_keys=True, separators=(",", ":")), flush=True)
    return row


def main():
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    cli = argparse.ArgumentParser()
    cli.add_argument("target", help="Revision-stamped executable or local lite-compute-dev:image")
    cli.add_argument("--large", action="store_true", help="Run three native 10-million-row trials")
    cli.add_argument("--reclaim", action="store_true", help="Use the preconfigured Docker pressure group")
    cli.add_argument(
        "--smoke", action="store_true", help="Run only the first trial, without a series verdict"
    )
    args = cli.parse_args()
    sequence = range(1, 4) if args.large else range(31)
    records = [measure(args, i) for i in (sequence[:1] if args.smoke else sequence)]
    if not args.smoke:
        assert not spill(records)["exceeded"]


if __name__ == "__main__":
    main()
