"""Incomplete bodies must release working space promptly on access loss."""

# SPDX-License-Identifier: Apache-2.0
import http.client
import tempfile
import time
import uuid
from pathlib import Path

from client import Client, lab, service, sha

size = 1024 * 1024
digest = sha(b"f" * size)


def slow(c, dataset):
    request = http.client.HTTPConnection(c.host, timeout=5)
    request.putrequest("POST", "/api/v1/datasets/" + dataset + "/drafts")
    for key, value in c.headers.items():
        request.putheader(key, value)
    request.putheader("Idempotency-Key", uuid.uuid4().hex)
    request.putheader("X-Content-SHA256", digest)
    request.putheader("Content-Length", str(size))
    request.endheaders(b"f" * 32768)
    return request


def wait_for(c, n):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        data = c.get("/storage")
        usage = data["usage"]
        if n and usage["staging"] >= n * 16384 and usage["reserved"] >= n * size:
            return
        if n == 0 and usage["reserved"] == usage["staging"] == 0:
            return
        time.sleep(0.03)
    raise AssertionError("working capacity did not follow authorization")


def blocked(c):
    health = http.client.HTTPConnection(c.host, timeout=2)
    try:
        for path in ["/healthz", "/readyz"]:
            health.request("GET", path)
            reply = health.getresponse()
            assert reply.status == 200
            reply.read()
    finally:
        health.close()
    body, headers = c.call("GET", "/datasets", expected=429)
    assert body["error"]["code"] == "CAPACITY" and headers["Retry-After"] == "1"


def study(c):
    for reason, n in (("grant", 1), ("source", 4), ("expiry", 1)):
        d = c.dataset("Temporary " + reason)
        grant = c.post(
            "/clients",
            dict(
                grants=["data:read", "data:write"],
                datasets=[d],
                expires=int(time.time()) + (3 if reason == "expiry" else 180),
            ),
        )
        client = Client(c.host, bearer=grant["token"])
        requests = []
        try:
            for _ in range(n):
                requests.append(slow(client, d))
            wait_for(c, n)
            if n == 4:
                blocked(c)
            start = time.monotonic()
            if reason == "grant":
                c.call("DELETE", "/clients/" + grant["client"]["id"])
            elif reason == "source":
                c.post("/datasets/" + d + "/revoke")
            wait_for(c, 0)
            elapsed = time.monotonic() - start
            assert elapsed < 4
            if reason != "source":
                assert c.get("/datasets/" + d + "/drafts")["items"] == []
            c.get("/datasets")
            print(reason, n, "stalled uploads stopped in seconds", round(elapsed, 5))
        finally:
            for request in requests:
                request.close()


def shutdown(root):
    with service(root) as (host, code, process):
        c = Client(host, code)
        d = c.dataset("Interrupt")
        request = slow(c, d)
        try:
            wait_for(c, 1)
            start = time.monotonic()
            process.terminate()
            assert process.wait(4) == 0
            print("Stopped during upload in seconds", round(time.monotonic() - start, 5))
        finally:
            request.close()
    with service(root, False) as (host, code, _):
        c = Client(host, code)
        wait_for(c, 0)
        assert not c.get("/datasets/" + d + "/drafts")["items"]


if __name__ == "__main__":
    with lab() as c:
        study(c)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-stalled-") as tmp:
        shutdown(Path(tmp) / "library")
