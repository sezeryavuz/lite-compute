"""An earlier rounded threshold remains visible but cannot certify a selection."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
import time
from pathlib import Path

from client import Client, service
from held_runs import blocked_transfer, old_receipt, pending, pending_attempt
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
    return v, r, old, c.export(r), old_receipt(c, r)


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
    blocked_transfer(c, v, bundle, link, "FILTER_REVIEW")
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
        pending_attempt(root, inputs[0], recipe(rule(boundary)))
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
