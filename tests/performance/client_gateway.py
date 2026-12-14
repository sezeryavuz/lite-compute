"""Test-only HTTPS termination on loopback inside the service network namespace."""

# SPDX-License-Identifier: Apache-2.0
import http.client
import json
import os
import ssl
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "maintenance"))
from client_workflow import exercise
from host_client import access, headers, host


class Gateway(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        if self.headers["Host"] != self.server.allowed or not self.path.startswith("/api/v1/"):
            self.send_error(403)
            return
        n = int(self.headers.get("Content-Length", "0"))
        if not 0 <= n <= 131072:
            self.send_error(413)
            return
        # No destination, forwarded identity or scheme is supplied by the caller.
        h = dict(headers)
        for key in ["Idempotency-Key", "Authorization", "Content-Type", "X-Content-SHA256", "If-Match"]:
            if key in self.headers:
                h[key] = self.headers[key]
        link = http.client.HTTPConnection(host, timeout=120)
        try:
            link.request(self.command, self.path, self.rfile.read(n) if n else None, h)
            response = link.getresponse()
            data = response.read(2**21 + 1)
            assert len(data) <= 2**21
            self.send_response(response.status)
            for key in ("Content-Type", "ETag"):
                if response.getheader(key):
                    self.send_header(key, response.getheader(key))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        finally:
            link.close()

    do_POST = do_PUT = do_GET


def main():
    assert os.getuid() == 65532 and len(Path("/proc/net/route").read_text().splitlines()) == 1
    inputs = json.load(sys.stdin)
    owner = access(inputs["code"])
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-gateway-") as folder:
        key, cert = Path(folder) / "key", Path(folder) / "cert"
        key.write_text(inputs["secret"])
        cert.write_text(inputs["cert"])
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        key.unlink()
        with ThreadingHTTPServer(("127.0.0.1", 0), Gateway) as gateway:
            gateway.allowed = "127.0.0.1:" + str(gateway.server_port)
            gateway.socket = tls.wrap_socket(gateway.socket, server_side=True)
            thread = threading.Thread(target=gateway.serve_forever, daemon=True)
            thread.start()
            try:
                untrusted = http.client.HTTPSConnection(gateway.allowed, timeout=10)
                try:
                    untrusted.connect()
                except ssl.SSLCertVerificationError:
                    pass
                else:
                    raise AssertionError("Untrusted HTTPS origin accepted")
                finally:
                    untrusted.close()
                result = exercise(owner, Path("/app/litecompute"), "https://" + gateway.allowed, ca=cert)
                print(json.dumps(result))
            finally:
                gateway.shutdown()
                thread.join(3)


if __name__ == "__main__":
    main()
