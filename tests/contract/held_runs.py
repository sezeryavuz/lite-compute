"""Replay and recovery checks shared by historical upgrade tests."""

# SPDX-License-Identifier: Apache-2.0
import json
import sqlite3
import time
from contextlib import closing

pending = "Q" * 26


def pending_attempt(root, v, recipe, *, marker=None, job_id=pending):
    # Reconstruct a saved owner job in this stopped synthetic library
    # without depending on scheduler timing or opening a live catalogue.
    stamp = int(time.time())
    data = dict(
        id=job_id,
        version=v["id"],
        dataset=v["dataset"],
        ownerSubmitted=True,
        created=stamp,
        state="queued",
        progress=0,
        recipe=recipe,
    )
    if marker is not None:
        data["numericLevels"] = marker
    with closing(sqlite3.connect(root / "catalog.sqlite")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute(
            "INSERT INTO records VALUES(?,?,?,?,?,0)",
            (job_id, "job", v["dataset"], json.dumps(data).encode(), stamp),
        )
        db.execute("INSERT INTO parents VALUES(?,?)", (job_id, v["id"]))
        db.commit()


def old_receipt(c, r):
    path = "/runs/" + r["id"] + "/exports"
    mode = dict(mode="receipt", audience="lab")
    _, header = c.call("POST", path + "/preview", mode)
    link = c.post(path, mode, match=header["ETag"], expected=201)
    c.get("/exports/" + link["id"] + "/manifest")
    return link["id"]


def blocked_transfer(c, v, bundle, link, reason):
    c.get("/exports/" + link + "/manifest", expected=403)
    c.get("/exports/" + link + "/bundle", expected=403)
    files, checksums = bundle
    plan = dict(checksums=checksums, version=v["id"])
    for key, name in [
        ("manifest", "manifest"),
        ("plan", "recipe"),
        ("reference", "result"),
        ("environment", "environment"),
    ]:
        plan[key] = json.loads(files[name + ".json"])
    for suffix in ["/inspect", "/preview", ""]:
        err = c.post("/replays" + suffix, plan, expected=422, match='"prior"')["error"]
        assert err["code"] == reason
