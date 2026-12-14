"""An earlier rounded threshold remains visible but cannot certify a selection."""

# SPDX-License-Identifier: Apache-2.0
import json
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from client import Client, service
from interface import Checked
from playwright.sync_api import sync_playwright
from selection_bounds import boundary, measure, recipe, reviewed, rule
from selection_bounds_browser import visit
from upgrade import again, recheck_reader


def make(c):
    v = measure(c)
    r = c.fit(v, recipe(rule(boundary)))
    assert r["result"]["counts"] == dict(total=3, selected=1, used=1)
    assert r["result"]["estimates"]["value"] == 1
    old = again(c, r)
    assert old["verification"]["state"] == "exact match"
    path = "/runs/" + r["id"] + "/exports"
    mode = dict(mode="receipt", audience="lab")
    _, header = c.call("POST", path + "/preview", mode)
    link = c.post(path, mode, match=header["ETag"], expected=201)
    c.get("/exports/" + link["id"] + "/manifest")
    return v, r, old, c.export(r), link["id"]


pending = "Q" * 26


def pending_attempt(root, v):
    # Reconstruct a saved owner job in this stopped synthetic library
    # without depending on scheduler timing or opening a live catalogue.
    stamp = int(time.time())
    data = dict(
        id=pending,
        version=v["id"],
        dataset=v["dataset"],
        ownerSubmitted=True,
        created=stamp,
        state="queued",
        progress=0,
        recipe=recipe(rule(boundary)),
    )
    with closing(sqlite3.connect(root / "catalog.sqlite")) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute(
            "INSERT INTO records VALUES(?,?,?,?,?,0)",
            (pending, "job", v["dataset"], json.dumps(data).encode(), stamp),
        )
        db.execute("INSERT INTO parents VALUES(?,?)", (pending, v["id"]))
        db.commit()


def check(host, code, v, first, old, bundle, link):
    c = Checked(host, code)
    plain = Client(host)
    grant = c.post(
        "/clients",
        dict(
            grants=["run:read", "export:result"], datasets=[v["dataset"]], expires=int(time.time()) + 300
        ),
    )
    limited = Client(host, bearer=grant["token"])
    job = c.get("/jobs/" + pending)
    assert job["state"] == "failed" and not job.get("run")
    assert job["error"]["code"] == "FILTER_PRECISION" and job["error"]["column"] == "x"
    restricted = limited.get("/jobs/" + pending)
    assert not restricted["recipe"] and "column" not in restricted["error"]
    assert restricted["error"]["code"] == "FILTER_PRECISION" and boundary not in str(restricted)
    query = "/runs?dataset=" + v["dataset"]
    saved = c.get(query)["items"]
    assert len(saved) == 2 and all(z["reviewFilter"] for z in saved)
    for r in (first, old):
        path = "/runs/" + r["id"]
        assert c.get(path) == dict(r, reviewFilter=True)
        plain.get(path, expected=401)
        # A restricted request gets no column, literal, selected rows or result.
        error = limited.get(path, expected=422)["error"]
        assert error["code"] == "FILTER_REVIEW" and "column" not in error and boundary not in str(error)
        for suffix in ["/replays/preview", "/replays"]:
            assert (
                c.post(path + suffix, match='"prior"', expected=422)["error"]["code"] == "FILTER_REVIEW"
            )
        for mode in ["receipt", "recipe", "full"]:
            for suffix in ["/exports/preview", "/exports"]:
                e = c.post(path + suffix, dict(mode=mode, audience="lab"), expected=422, match='"prior"')
                assert e["error"]["code"] == "FILTER_REVIEW"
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
        assert err["code"] == "FILTER_REVIEW"
    assert c.get(query)["items"] == saved
    updated = c.fit(v, recipe(rule(reviewed)))
    assert "reviewFilter" not in updated and updated["result"]["counts"]["used"] == 2
    diff = c.get("/runs/" + old["id"] + "/compare?with=" + updated["id"])
    assert diff["reviewFilter"] and [t["selected"] for t in diff["counts"]] == [1, 2]
    assert "predicate" in diff["differences"]
    assert "reviewFilter" not in c.get("/runs/" + updated["id"] + "/compare?with=" + updated["id"])
    assert abs(updated["result"]["estimates"]["value"] - 5**0.5) < 1e-12
    # The corrected calculation still starts from the earlier CSV
    # version. Verify its reconstruction separately from the filter.
    reconstructed = recheck_reader(c, v, updated)
    assert reconstructed["recipe"] == updated["recipe"]
    return updated, reconstructed


if __name__ == "__main__":
    prior, candidate = (Path(v).resolve(strict=True) for v in sys.argv[1:])
    assert prior != candidate
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-checked-limits-") as tmp:
        root = Path(tmp) / "lab"
        with service(root, executable=prior) as (host, code, _):
            inputs = make(Client(host, code))
        pending_attempt(root, inputs[0])
        with service(root, False, executable=candidate) as (host, code, _), sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
            try:
                visit(browser, host, code, 320, archived=True)
            finally:
                browser.close()
        with service(root, False, executable=candidate) as (host, code, _):
            updated, reconstructed = check(host, code, *inputs)
        with service(root, False, executable=candidate) as (host, code, _):
            c = Client(host, code)
            assert c.get("/runs/" + inputs[1]["id"]) == dict(inputs[1], reviewFilter=True)
            assert c.get("/runs/" + updated["id"]) == updated
            assert c.get("/runs/" + reconstructed["id"]) == reconstructed
            same = again(c, reconstructed)
            assert same["verification"]["state"] == "exact match" and not same["verification"]["cache"]
            assert same["result"]["hashes"] == reconstructed["result"]["hashes"]
    print("Queued earlier threshold stopped. Restricted status withheld the column and recipe.")
    print("Earlier 1-row filter preserved with a warning. Replay, receipts and export held.")
    print("Deliberate 2-row correction, comparison and exact replay survived restart.")
