"""Start a disposable remote service and a separate TLS client with egress denied."""

# SPDX-License-Identifier: Apache-2.0
import json
import subprocess
import tempfile
from pathlib import Path

import hosted


def trial():
    volume = hosted.volume("clients")
    ready = hosted.start(volume, True)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-tls-") as temp:
        secret, cert = Path(temp) / "key", Path(temp) / "cert"
        subprocess.run(
            [
                "openssl",
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-subj",
                "/CN=127.0.0.1",
                "-addext",
                "subjectAltName=IP:127.0.0.1",
                "-keyout",
                secret,
                "-out",
                cert,
            ],
            capture_output=True,
            check=True,
        )
        request = json.dumps(dict(code=hosted.owner, secret=secret.read_text(), cert=cert.read_text()))
    paths = ["tests", "testdata", "web/examples", "examples"]
    mounts = ["type=bind,src=" + str(hosted.root / p) + ",dst=/trial/" + p + ",readonly" for p in paths]
    reply = hosted.once(
        "remote",
        "-B",
        "/trial/tests/performance/client_gateway.py",
        mounts=mounts,
        data=request,
        network="container:" + hosted.service,
        python=True,
    )
    summary = json.loads(reply)
    assert summary["adapterIdle"] > 0 and summary["initAndListMs"] > 0
    hosted.stop()
    hosted.emit(dict(verified="REST CLI MCP HTTPS", ready=ready, clients=summary))


if __name__ == "__main__":
    try:
        trial()
    finally:
        hosted.cleanup()
