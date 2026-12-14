"""Synthetic TLS gateway and unprivileged WebDriver in a disposable Linux VM.

Run only through browser_host.py, inside the service's disconnected network
namespace. No browser packages are installed in the application image.
"""

# SPDX-License-Identifier: Apache-2.0
import base64
import hashlib
import http.client
import json
import os
import resource
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

host = "study.example.test"
origin = "https://" + host
now = time.monotonic
observations = {"requests": 0, "sentBytes": 0, "receivedBytes": 0, "runs": [], "errors": []}


def observed_run(run):
    """Export only the result fields used by the offline verifier."""
    result = run["result"]
    item = dict(core=result["hashes"]["core"], counts=result["counts"])
    if "verification" in run:
        item["state"] = run["verification"]["state"]
    return item


class Gateway(BaseHTTPRequestHandler):
    """A single fixed upstream. Header and body logs are disabled."""

    def log_message(self, *args):
        return

    def request_service(self):
        assert (
            self.headers["Host"] == host and self.path.startswith("/") and not self.path.startswith("//")
        )
        assert "Transfer-Encoding" not in self.headers
        n = int(self.headers.get("Content-Length", "0"))
        assert 0 <= n <= 128 * 2**20
        body = self.rfile.read(n) if n else None
        headers = {
            k: self.headers[k]
            for k in (
                "Host",
                "Cookie",
                "Origin",
                "Content-Type",
                "If-Match",
                "Prefer",
                "X-Parent-Version",
                "Submission-Id",
                "Idempotency-Key",
                "X-Content-SHA256",
                "X-CSRF-Token",
            )
            if self.headers.get(k)
        }
        headers["X-Forwarded-Proto"] = "https"
        client = http.client.HTTPConnection("127.0.0.1", 8761, timeout=100)
        try:
            client.request(self.command, self.path, body, headers)
            r = client.getresponse()
            out = r.read()
            if self.command == "PUT" and self.path.endswith("/schema"):
                assert headers.get("Prefer") == "respond-async" and r.status == 202
                observations["validations"] = observations.get("validations", 0) + 1
            observations["requests"] += 1
            observations["sentBytes"] += len(out)
            observations["receivedBytes"] += n
            if (
                self.command == "GET"
                and r.status == 200
                and self.path.startswith("/api/v1/runs/")
                and self.path.count("/") == 4
            ):
                observations["runs"].append(observed_run(json.loads(out)))
            if (
                r.status >= 400
                and self.path != "/favicon.ico"
                and not (self.path == "/api/v1/session" and r.status == 401)
            ):
                observations["errors"].append(r.status)
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("date", "transfer-encoding", "content-length", "connection"):
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
        finally:
            client.close()

    do_POST = do_PUT = do_GET = do_DELETE = request_service


def tls(folder):
    key, cert = folder / "key", folder / "cert"

    def openssl(*args):
        return subprocess.check_output(["openssl", *args], stderr=subprocess.DEVNULL)

    openssl(
        "req",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-x509",
        "-days",
        "1",
        "-subj",
        "/CN=" + host,
        "-addext",
        "subjectAltName=DNS:" + host,
        "-out",
        cert,
        "-keyout",
        key,
    )
    pub = openssl("pkey", "-in", key, "-pubout", "-outform", "DER")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert, key)
    key.unlink()
    cert.unlink()
    return ctx, base64.b64encode(hashlib.sha256(pub).digest()).decode()


def monitor(pid, done):
    # Driver plus its descendants. RSS sums may count shared pages repeatedly.
    def sample(item, seen):
        if item in seen:
            return 0
        seen.add(item)
        path = Path("/proc") / str(item)
        try:
            pages = int((path / "statm").read_text().split()[1])
            links = set()
            for f in (path / "task").glob("*/children"):
                links.update(map(int, f.read_text().split()))
        except (OSError, IndexError):
            return 0
        return pages * os.sysconf("SC_PAGE_SIZE") + sum(sample(child, seen) for child in links)

    while not done.is_set():
        count = sample(pid, set())
        observations["browserRSS"] = max(observations.get("browserRSS", 0), count)
        done.wait(0.05)


class ReplacedNode(RuntimeError):
    """A lookup returned a node that disappeared before it was inspected."""


class Driver:
    def __init__(self, pin, output):
        self.path = ""
        for _ in range(100):
            try:
                if self.request("GET", "/status")["ready"]:
                    break
            except OSError:
                time.sleep(0.05)
        reply = self.request(
            "POST",
            "/session",
            {
                "capabilities": {
                    "alwaysMatch": {
                        "browserName": "chrome",
                        "goog:chromeOptions": {
                            "binary": "/usr/bin/chromium",
                            "args": [
                                "--headless",
                                "--disable-gpu",
                                "--disable-software-rasterizer",
                                "--use-gl=disabled",
                                "--in-process-gpu",
                                "--disable-background-networking",
                                "--disable-component-update",
                                "--no-first-run",
                                "--window-size=1280,960",
                                "--disable-sync",
                                "--host-resolver-rules=MAP " + host + " 127.0.0.1",
                                "--ignore-certificate-errors-spki-list=" + pin,
                            ],
                            "prefs": {
                                "credentials_enable_service": False,
                                "profile.password_manager_enabled": False,
                                "download.default_directory": str(output),
                                "download.prompt_for_download": False,
                            },
                        },
                    }
                }
            },
        )
        self.path = "/session/" + reply["sessionId"]
        observations["browser"] = reply["capabilities"]["browserVersion"]

    def request(self, method, path, data=None):
        client = http.client.HTTPConnection("127.0.0.1", 9515, timeout=100)
        try:
            client.request(
                method,
                self.path + path,
                json.dumps(data) if data is not None else None,
                {"Content-Type": "application/json"},
            )
            r = client.getresponse()
            reply = json.loads(r.read())["value"]
            if r.status == 404 and reply.get("error") == "stale element reference":
                raise ReplacedNode("WebDriver stale element reference")
            if r.status != 200:
                raise RuntimeError(
                    "WebDriver "
                    + reply.get("error", "error")[:40]
                    + " at "
                    + method
                    + " "
                    + path.rsplit("/", 1)[-1][:16]
                )
            return reply
        finally:
            client.close()

    def element(self, selector):
        end = now() + 50
        while now() < end:
            elements = self.request("POST", "/elements", {"using": "css selector", "value": selector})
            if elements:
                path = "/element/" + next(iter(elements[0].values()))
                try:
                    if self.request("GET", path + "/displayed"):
                        return path
                except ReplacedNode:
                    # A render can replace a control during lookup. Keep
                    # the original deadline. Never resend a click or edit.
                    pass
            time.sleep(0.08)
        raise TimeoutError(selector)

    def click(self, selector):
        self.request("POST", self.element(selector) + "/click", {})

    def text(self, selector):
        return self.request("GET", self.element(selector) + "/text")

    def fill(self, selector, value):
        self.request("POST", self.element(selector) + "/value", {"text": value})


def run(d, folder, code, replay, current):
    start = now()
    d.request("POST", "/url", {"url": origin + "/"})
    d.fill("#pair input", code)
    d.click("#pair button")
    d.element("#motion")
    assert "small" in d.text("#profile")
    observations["pairSeconds"] = round(now() - start, 5)
    for index, (name, control, heading, counts) in enumerate(
        [
            ("A", "#motion", "2 m/s", [7, 6, 5]),
            ("B", "#assay", "B minus A", [10, 9, 7]),
            ("C", "#factor", "Coefficients", [120000] * 3),
        ]
    ):
        t = now()
        file = folder / (name + ".lcr")
        if replay:
            d.click("#replay")
            d.fill("#bundle", str(file))
            d.click("#inspect")
            if current:
                d.element("#permit")
                review = d.text("#transfer")
                assert ("selects its targets" in review) == (name != "A")
                assert ("reference diagnostics as a temporary draft" in review) == (name != "A")
            d.click("#permit")
            d.click("#recompute")
        else:
            d.click(control)
            d.click("#review")
            d.click("#freeze")
            if name == "B":
                d.click("#reviewSteps")
                d.click("#derive")
            if name != "A":
                d.click("#designReview")
            if name != "C":
                choice = "complete_pairs" if name == "A" else "complete_cases"
                d.click('#missing option[value="' + choice + '"]')
            d.click("#preview")
            d.click("#run")
        d.element("#export")
        answer = d.text("main")
        assert heading in answer
        if current:
            assert ("OpenBLAS targets" in answer) == (name != "A")
            assert "No complete report" not in answer
        observations[name] = {"seconds": round(now() - t, 5)}
        sample = observations["runs"][index]
        assert [sample["counts"][k] for k in ("total", "selected", "used")] == counts
        if replay:
            assert "Fresh replay · exact match" in d.text("main")
            assert sample["state"] == "exact match"
        else:
            assert "state" not in sample
            d.click("#export")
            d.click('#mode option[value="full"]')
            d.click("#examine")
            d.click("#save")
            deadline = now() + 40
            output = folder / "full.lcr"
            while not output.is_file() and now() < deadline:
                time.sleep(0.1)
            output.rename(file)
            observations[name]["bundleBytes"] = file.stat().st_size
            observations[name]["withExport"] = round(now() - t, 5)
        d.click("#home")
        d.element("#motion")
    d.click("#settings")
    d.element("#providers h2")
    d.click("#exit")
    d.element("#pair")
    assert len(observations["runs"]) == 3 and not observations["errors"]
    assert observations.get("validations", 0) == 3
    assert (
        observations["runs"][0]["core"]
        == "f337ff1d9f71253284c54fa89c1883f594d7cf87eccc105a749fae69845ff424"
    )
    observations["elapsed"] = round(now() - start, 5)


def main():
    assert sys.platform == "linux" and os.getuid() == 0
    assert [n for _, n in socket.if_nameindex()] == ["lo"]
    # Bind the gateway before dropping privileges. No browser, driver, TLS
    # implementation or owner input is run under the privileged identity.
    proxy = ThreadingHTTPServer(("127.0.0.1", 443), Gateway)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    os.umask(0o077)
    os.setgroups([])
    os.setgid(65533)
    os.setuid(65533)
    assert os.geteuid() == 65533
    folder = Path(sys.argv[1]).resolve()
    assert folder.name.startswith("lite-compute-dev-") and folder.stat().st_uid == os.getuid()
    os.chdir(folder)
    os.environ.clear()
    os.environ.update(PATH="/usr/bin:/bin", HOME=str(folder), LANG="C.UTF-8", TMPDIR=str(folder))
    spec = json.load(sys.stdin)
    with tempfile.TemporaryDirectory(dir=folder, prefix="private-") as tmp:
        base = Path(tmp)
        os.environ.update(HOME=tmp, TMPDIR=str(folder))
        ctx, pin = tls(base)
        proxy.socket = ctx.wrap_socket(proxy.socket, server_side=True)
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        done = threading.Event()
        proc = subprocess.Popen(
            ["chromedriver", "--port=9515", "--allowed-ips=127.0.0.1"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
        )
        thread = threading.Thread(target=monitor, args=(proc.pid, done))
        thread.start()
        try:
            driver = Driver(pin, folder)
            try:
                run(driver, folder, spec["code"], spec["replay"], spec["current"])
            finally:
                try:
                    driver.request("DELETE", "")
                except RuntimeError:
                    pass
        finally:
            done.set()
            thread.join(3)
            proc.terminate()
            proc.wait(timeout=12)
            proxy.shutdown()
            proxy.server_close()
    assert observations["browserRSS"] > 0
    print(json.dumps(observations))


if __name__ == "__main__":
    main()
