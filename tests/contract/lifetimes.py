# SPDX-License-Identifier: Apache-2.0
"""Withdraw an active and a queued grant without exposing partial results."""

import hashlib
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from client import Client, service
from formats import col
from motion import raw, schema
from validation import submit, wait_for


def issue(c, d):
    issued = c.post(
        "/clients", dict(grants=["data:read", "data:write"], datasets=[d], expires=int(time.time()) + 120)
    )
    return Client(c.host, bearer=issued["token"]), issued["client"]["id"]


def until_normalization(path, future):
    until = time.monotonic() + 30
    while time.monotonic() < until:
        if future.done():
            future.result()
            raise AssertionError("Validation ended before withdrawal")
        for output in (path / "scratch").glob("lc-*/normalized.tsv"):
            try:
                if output.stat().st_size > 0:
                    return
            except FileNotFoundError:
                pass
        time.sleep(0.01)
    raise AssertionError("Worker did not start normalization")


def operation(scope, purpose):
    # Different requests with the same first hex digit in the retry
    # ledger must be independent, including cancellations and logout.
    for n in range(2048):
        key = f"validation-{purpose}-{n:04d}"
        if hashlib.sha256((scope + "\x00" + key).encode()).hexdigest().startswith("a"):
            return key
    raise AssertionError("No synthetic operation key")


def trial(c, path):
    d = c.dataset("Withdrawal")
    upload = "/datasets/" + d + "/drafts"
    big = c.post(upload, b"x\n" + b"1.23\n" * 460000)
    small = c.post(upload, raw)
    check = "/drafts/" + big["id"]
    review = check + "/schema"
    spec = dict(format="csv", columns=[col("x", "decimal", scale=2, unit="mm")])
    for action in ("logout", "withdraw"):
        client, token = issue(c, d)
        other, queued_token = issue(c, d)
        with ThreadPoolExecutor(1) as pool:
            current = pool.submit(
                client.call, "PUT", review, spec, expected=404, key=operation(token, action)
            )
            until_normalization(path, current)
            live = c.get("/storage")["usage"]["reserved"]
            waiting, _ = submit(other, small, schema, key=operation(queued_token, "queued"))
            usage = c.get("/storage")
            assert usage["queue"]["queued"] == 1 and usage["usage"]["reserved"] > live
            c.call("DELETE", "/clients/" + queued_token, key=operation("owner", "prune-" + action))
            state, _ = wait_for(c, waiting, "failed")
            assert state["validation"]["error"]["code"] == "INTERRUPTED"
            usage = c.get("/storage")
            assert usage["queue"]["queued"] == 0 and usage["usage"]["reserved"] == live
            if action == "logout":
                client.call("DELETE", "/session", key=operation(token, "leave"))
            else:
                c.call("DELETE", "/clients/" + token, key=operation("owner", "withdraw"))
            value, _ = current.result(timeout=10)
            assert value["error"]["code"] == "NOT_FOUND" and "table" not in value
        client.get(check, expected=401)
        after = c.get(check)
        assert "table" not in after and not after["material"]["id"]
        assert not list((path / "scratch").glob("lc-*"))
        usage = c.get("/storage")
        assert not usage["usage"]["reserved"] and not usage["usage"]["physical"]
        assert usage["queue"] == dict(slotsUsed=0, active=0, queued=0)
    done, _ = submit(c, small, schema)
    reviewed, _ = wait_for(c, done, "succeeded")
    assert reviewed["table"]["rows"] == 7
    print(
        "Revoked queued reservations, active synchronous validation and logout released all working space"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-rights-") as tmp:
        path = Path(tmp) / "library"
        with service(path) as (host, code, _):
            trial(Client(host, code), path)
