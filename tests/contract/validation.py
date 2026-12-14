# SPDX-License-Identifier: Apache-2.0
"""Poll, retry, supersede, cancel and recover validation through the supported API."""

import json
import signal
import sqlite3
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from client import Client, service
from formats import col
from motion import raw, schema


def submit(client, draft, spec, **opts):
    previous = client.headers
    client.headers = {**previous, "Prefer": "respond-async"}
    try:
        state, h = client.call(
            "PUT", "/drafts/" + draft["id"] + "/schema", spec, expected=opts.pop("expected", 202), **opts
        )
        if "validation" in state:
            assert h["Location"] == "/api/v1/drafts/" + draft["id"] and h["ETag"]
        return state, h
    finally:
        client.headers = previous


def wait_for(c, u, state, terminal=True):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        d, h = c.call("GET", "/drafts/" + u["id"])
        check = d["validation"]
        assert check["id"] == u["validation"]["id"]
        if check["state"] == state:
            assert (check["progress"] == 100) == terminal
            assert (state == "succeeded") == ("table" in d)
            return d, h
        assert check["state"] in ("queued", "running", "cancelling"), check["state"]
        assert "table" not in d
        time.sleep(0.01)
    raise AssertionError("validation stalled")


def cancel(c, draft, expected=200):
    return c.post(
        "/drafts/" + draft["id"] + "/validation/cancel",
        dict(validation=draft["validation"]["id"]),
        expected=expected,
    )


def version_path(d):
    return "/datasets/" + d + "/versions"


def simple(c, d):
    u = c.post("/datasets/" + d + "/drafts", raw)
    key = uuid.uuid4().hex
    previous = c.headers
    c.headers = {**previous, "Prefer": "respond-async"}
    with ThreadPoolExecutor(20) as pool:
        replies = list(
            pool.map(
                lambda _: c.call("PUT", "/drafts/" + u["id"] + "/schema", schema, key=key, expected=202),
                range(20),
            )
        )
    c.headers = previous
    assert len({z[0]["validation"]["id"] for z in replies}) == 1
    assert sum(h.get("Idempotency-Replayed") == "true" for _, h in replies) == 19
    job = replies[0][0]
    reviewed, h = wait_for(c, job, "succeeded")
    assert reviewed["table"]["rows"] == 7
    c.call("PUT", "/drafts/" + u["id"] + "/schema", schema, key=key, expected=409)
    assert cancel(c, job) == reviewed
    invalid = dict(schema, columns=schema["columns"][:1])
    bad, _ = submit(c, u, invalid)
    failed, _ = wait_for(c, bad, "failed")
    assert failed["validation"]["error"]["code"]
    submit(c, u, schema, expected=410, key=key)
    cancel(c, job, 412)
    c.post(version_path(d), dict(draft=u["id"]), match=h["ETag"], expected=412)
    latest, _ = submit(c, u, schema)
    row, h2 = wait_for(c, latest, "succeeded")
    assert row["table"] == reviewed["table"] and h2["ETag"] != h["ETag"]
    c.post(version_path(d), dict(draft=u["id"]), match=h["ETag"], expected=412)
    v = c.post(version_path(d), dict(draft=u["id"]), match=h2["ETag"])
    assert v["table"] == row["table"]
    c.get("/drafts/" + u["id"], expected=404)
    path = "/datasets/" + d + "/drafts"
    assert c.get(path)["items"] == []
    other = c.dataset("Separate experiment")
    token = c.post("/clients", dict(grants=["data:read"], datasets=[d], expires=int(time.time()) + 60))
    reader = Client(c.host, bearer=token["token"])
    reader.get("/datasets/" + other + "/drafts", expected=404)
    c.headers["X-Parent-Version"] = v["id"]
    c.post("/datasets/" + other + "/drafts", raw, expected=404)
    upload_key = uuid.uuid4().hex
    revised = c.post(path, raw, key=upload_key)
    del c.headers["X-Parent-Version"]
    c.post(path, raw, key=upload_key, expected=409)
    assert c.get(path)["items"][0]["parent"] == v["id"] == revised["parent"]
    submit(c, revised, dict(format="unsupported", columns=schema["columns"]), expected=422)
    job, _ = submit(c, revised, schema)
    wait_for(reader, job, "succeeded")
    _, h = c.call("GET", "/drafts/" + revised["id"])
    item = reader.get(path + "?limit=1")["items"][0]
    assert set(item) == {
        "id",
        "bytes",
        "sha256",
        "format",
        "validation",
        "created",
        "expires",
        "parent",
        "state",
    }
    assert item["state"] == "succeeded" and item["validation"] == job["validation"]["id"]
    assert item["created"] < item["expires"]
    cancel(reader, job, expected=403)
    c.post(version_path(d), dict(draft=revised["id"]), match=h["ETag"], expected=412)
    v2 = c.post(version_path(d), dict(draft=revised["id"], parent=v["id"]), match=h["ETag"])
    assert v2["parent"] == v["id"] and c.get(path)["items"] == []


def parsing(c, root, heavy):
    """Wait for actual numeric rows, not just admission of the validation."""
    spec = dict(format="csv", columns=[col("x", "int64", unit="1")])
    task, _ = submit(c, heavy, spec)
    wait_for(c, task, "running", False)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        for path in (root / "scratch").glob("lc-*/normalized.tsv"):
            try:
                if path.stat().st_size:
                    return task, spec
            except FileNotFoundError:
                pass
        row = c.get("/drafts/" + task["id"])["validation"]
        assert row["id"] == task["validation"]["id"]
        assert row["state"] == "running", (row["state"], row.get("error", {}).get("code"))
        time.sleep(0.01)
    raise AssertionError("No normalized rows available")


def interrupt(c, root, process, active, pending, *jobs):
    """Hold a read snapshot of this synthetic catalogue across the crash."""
    assert c.get("/storage")["queue"] == dict(active=1, queued=1 + len(jobs), slotsUsed=1)
    url = (root / "catalog.sqlite").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(url, uri=True)) as db:
        # DELETE-mode SQLite requires an exclusive lock to commit. Keep the
        # read transaction open until the coordinator has stopped so there
        # can be no intervening state change after the last observation.
        assert db.execute("PRAGMA journal_mode").fetchone() == ("delete",)
        db.execute("BEGIN")
        for draft, state in [(active, "running"), (pending, "queued")]:
            row = db.execute("SELECT doc FROM records WHERE id=? AND kind='draft'", (draft["id"],))
            v = json.loads(row.fetchone()[0])["validation"]
            assert v["id"] == draft["validation"]["id"]
            assert v["state"] == state, (v["state"], v.get("error", {}).get("code"))
        for job in jobs:
            row = db.execute("SELECT doc FROM records WHERE id=? AND kind='job'", (job["id"],))
            assert json.loads(row.fetchone()[0])["state"] == "queued"
        process.kill()
        assert process.wait(10) == -signal.SIGKILL


def occupied(c, d, root):
    path = "/datasets/" + d + "/drafts"
    heavy = c.post(path, b"x\n" + b"1234567\n" * 290000)
    more = [c.post(path, raw) for _ in range(5)]
    items = c.get(path + "?offset=1&limit=3")["items"]
    assert [row["id"] for row in items] == [u["id"] for u in reversed(more[:-1])][:3]
    assert all(row["state"] == "uploaded" for row in items)
    c.get(path + "?limit=0", expected=422)
    # A missing unit rejects this same file before the first row.
    wrong, _ = submit(c, heavy, dict(format="csv", columns=[col("x", "int64")]))
    invalid, _ = wait_for(c, wrong, "failed")
    assert invalid["validation"]["error"]["code"] == "UNIT"
    assert "table" not in invalid and not invalid["material"]["id"]
    active, spec = parsing(c, root, heavy)
    queued = [submit(c, item, schema)[0] for item in more[:4]]
    assert all(d["validation"]["state"] == "queued" for d in queued)
    assert c.get("/storage")["queue"] == dict(active=1, queued=4, slotsUsed=1)
    assert submit(c, more[-1], schema, expected=429)[1]["Retry-After"]
    assert submit(c, heavy, spec, expected=409)[0]["error"]["code"] == "VALIDATION_ACTIVE"
    assert cancel(c, queued[0])["validation"]["state"] == "cancelled"
    assert cancel(c, queued[0])["validation"]["state"] == "cancelled"
    assert cancel(c, active)["validation"]["state"] == "cancelling"
    wait_for(c, active, "cancelled")
    for pending in queued[1:]:
        wait_for(c, pending, "succeeded")
    assert "table" not in c.get("/drafts/" + queued[0]["id"])
    # The bearer loses authority during a lengthy validation. Its output
    # must remain invisible even if it was already materialized.
    token = c.post(
        "/clients", dict(grants=["data:write", "data:read"], datasets=[d], expires=int(time.time()) + 120)
    )
    guest = Client(c.host, bearer=token["token"])
    check, _ = parsing(guest, root, heavy)
    c.call("DELETE", "/clients/" + token["client"]["id"])
    failed, _ = wait_for(c, check, "failed")
    assert "table" not in failed and not failed["material"]["id"]
    guest.get("/drafts/" + heavy["id"], expected=401)
    assert failed["validation"]["error"]["code"] == "INTERRUPTED"
    return heavy, more[-1]


def main():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-validation-") as root:
        path = Path(root) / "lab"
        with service(path) as (host, code, server):
            c = Client(host, code)
            d = c.dataset("Review")
            simple(c, d)
            heavy, small = occupied(c, d, path)
            active, spec = parsing(c, path, heavy)
            queued, _ = submit(c, small, schema)
            assert queued["validation"]["state"] == "queued"
            interrupt(c, path, server, active, queued)
        with service(path, fresh=False) as (host, code, _):
            c = Client(host, code)
            recovery = c.get("/storage")["recovery"]
            assert recovery["queued"] == 1 and recovery["running"] == 1, recovery
            assert recovery["scratch"] == 1 and recovery["cancelling"] == 0
            assert set(recovery) == {
                "time",
                "queued",
                "running",
                "cancelling",
                "requests",
                "scratch",
                "staged",
            }
            failed, _ = wait_for(c, active, "failed")
            assert failed["validation"]["error"]["code"] == "INTERRUPTED"
            assert "table" not in failed and not failed["material"]["id"]
            complete, _ = wait_for(c, queued, "succeeded")
            assert complete["table"]["rows"] == 7
            assert c.get("/storage")["usage"]["reserved"] == 0
            # The interrupted source remains available for an explicit new
            # review. Completing it proves the interrupted schema was valid.
            restarted, _ = submit(c, heavy, spec)
            assert restarted["validation"]["id"] != active["validation"]["id"]
            typed, _ = wait_for(c, restarted, "succeeded")
            assert typed["table"]["rows"] == 290000 and typed["material"]["id"]
            assert typed["raw"] == heavy["raw"]
            assert c.get("/storage")["usage"]["reserved"] == 0
    print("Validation retries, queue bounds, cancellation, access expiry and 290,000-row recovery passed")


if __name__ == "__main__":
    main()
