"""Interrupt a large production upload after one or two complete staging windows."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import http.client
import json
import signal
import tempfile
import time
import uuid
from contextlib import closing
from pathlib import Path

from client import Client, service
from interruption import audit, check_staging
from motion import check, raw, recipe, schema

block = (b"0123456789abcdef" * 31 + b"0123456789abcde\n") * 2048
assert len(block) == 2**20
digests = {
    33: "4e0e49f9edb230880c210306eeee51fe7bdd73fe5a0b63a39260cb516ce2a2a0",
    65: "eb2c73f6316a9f1e9e93f011c02138b46a104d78f2fcfe40e18e425a4a7453b9",
    66: "4a760f33f689b892b039657160a1856b4f697c10d5c94bc4e814a9c9cdae70a1",
}


def start(c, endpoint, key):
    conn = http.client.HTTPConnection(c.host, timeout=20)
    conn.putrequest("POST", "/api/v1" + endpoint)
    headers = {
        **c.headers,
        "Idempotency-Key": key,
        "X-Content-SHA256": digests[66],
        "Content-Length": str(66 * len(block)),
    }
    for name, value in headers.items():
        conn.putheader(name, value)
    conn.endheaders()
    return conn


def run(root, size):
    key = uuid.uuid4().hex
    length = size * len(block)
    with service(root) as (host, code, child):
        c = Client(host, code)
        v = c.upload(c.dataset("Motion"), raw, schema)
        saved = c.fit(v, recipe)
        package = c.export(saved)
        endpoint = "/datasets/" + c.dataset("Interrupted intake") + "/drafts"
        with closing(start(c, endpoint, key)) as conn:
            for _ in range(size):
                conn.send(block)
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                if c.get("/storage")["usage"]["staging"] == length:
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("Did not observe the expected prefix")
            child.kill()
            assert child.wait(8) == -signal.SIGKILL

    with service(root, False) as (host, code, _):
        c = Client(host, code)
        assert c.get(endpoint)["items"] == []
        (partial,) = (root / "staging").iterdir()
        with partial.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == digests[size]
        with closing(start(c, endpoint, key)) as conn:
            response = conn.getresponse()
            assert response.status == 409 and json.load(response)["error"]["code"] == "UNCERTAIN"
        assert c.get(endpoint)["items"] == []
        check_staging(c, root, "written")
        check(v, c.replay(v, package), 0)
        assert c.export(saved) == package
        with closing(start(c, endpoint, uuid.uuid4().hex)) as conn:
            for _ in range(66):
                conn.send(block)
            response = conn.getresponse()
            assert response.status == 201 and json.load(response)["raw"]["sha256"] == digests[66]
        assert len(c.get(endpoint)["items"]) == 1
        usage = c.get("/storage")["usage"]
        assert usage["reserved"] == usage["staging"] == 0
        assert not any((root / "staging").iterdir())
    audit(root)
    print(
        size,
        "MiB cut, uncertain retry, aged prefix cleanup, fresh upload and exact replay passed",
        flush=True,
    )


if __name__ == "__main__":
    for n in (33, 65):
        with tempfile.TemporaryDirectory(prefix="lite-compute-dev-prefix-") as tmp:
            run(Path(tmp) / "library", n)
