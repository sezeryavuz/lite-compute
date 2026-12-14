"""Keep older ambiguous matches for inspection across a service replacement."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
import time
from pathlib import Path

from ancestry import rows
from client import Client, service
from interface import Checked
from matching import link, pair, spread, visits
from matching_browser import stop
from playwright.sync_api import expect, sync_playwright
from unit_labels_browser import fit, open_page
from upgrade import again


def withheld(response):
    assert response["error"]["code"] == "KEY_REVIEW"


def journey(root, older, current):
    request = dict(method="moments@1.0.0", floatReview=True, response="pre")
    sort = dict(op="sort", keys=["subject"])
    with service(root, executable=older) as (host, code, _):
        c = Client(host, code)
        v = visits(c)
        w = c.transform(v, [spread])
        copied = c.transform(w, [sort])
        assert rows(c, w)["items"][0]["left"] == [1, 2]
        run = c.fit(copied, request)
        assert run["result"]["estimates"]["groups"]["all"]["sum"] == 3
        assert again(c, run)["verification"]["state"] == "exact match"
        files, sums = c.export(run)
        rp = "/runs/" + run["id"]
        body = dict(mode="receipt", audience="lab")
        _, hdr = c.call("POST", rp + "/exports/preview", body)
        ticket = c.post(rp + "/exports", body, match=hdr["ETag"])
        old = "/exports/" + ticket["id"] + "/manifest"
        assert c.get(old)["mode"] == "receipt"
        left, right = [pair(c, "float64", first) for first in (True, False)]
        linked = c.transform(left, [link], right=right["id"])
        assert rows(c, linked)["items"][0]["right"] == [1]
        left, right = [pair(c, "decimal", first) for first in (True, False)]
        correct = c.transform(left, [link], right=right["id"])
        assert "right" not in rows(c, correct)["items"][0]
    with service(root, False, executable=current) as (host, code, _):
        checked = Checked(host, code)
        c = Client(host)
        c.headers = checked.headers
        assert checked.get("/versions/" + v["id"]) == v
        assert checked.get("/versions/" + correct["id"]) == correct
        c.transform(correct, [sort])
        for held in [w, copied, linked]:
            path = "/versions/" + held["id"]
            assert checked.get(path) == dict(held, reviewKeys=True)
            assert rows(c, held)["items"]
            c.transform(held, [sort], error="KEY_REVIEW")
            withheld(c.post(path + "/preview", request, expected=422))
            withheld(c.post(path + "/jobs", request, match='"invalid"', expected=422))
        c.transform(left, [link], right=linked["id"], error="KEY_REVIEW")
        for suffix in ["", "?view=summary"]:
            entries = checked.get("/datasets/" + v["dataset"] + "/versions" + suffix)["items"]
            assert [item.get("reviewKeys", False) for item in entries] == [True, True, False]
        assert checked.get(rp) == dict(run, reviewKeys=True)
        entries = checked.get("/runs?dataset=" + v["dataset"])["items"]
        assert len(entries) == 2 and all(item["reviewKeys"] for item in entries)
        for mode in ("receipt", "recipe", "full"):
            withheld(c.post(rp + "/exports/preview", dict(body, mode=mode), expected=422))
        c.get(old, expected=403)
        grant = c.post(
            "/clients", dict(grants=["run:read"], datasets=[v["dataset"]], expires=int(time.time()) + 300)
        )
        withheld(Client(host, bearer=grant["token"]).get(rp, expected=422))
        Client(host).get(rp, expected=401)
        withheld(c.post(rp + "/replays/preview", expected=422))
        c.replay(copied, (files, sums), bad="KEY_REVIEW")
        inspection = dict(
            manifest=json.loads(files["manifest.json"]),
            plan=json.loads(files["recipe.json"]),
            reference=json.loads(files["result.json"]),
            environment=json.loads(files["environment.json"]),
            checksums=sums,
        )
        withheld(c.post("/replays/inspect", inspection, expected=422))
        print(
            "Prior pivot, descendant, rounded join, exact join, issued ticket and receipt access checked"
        )
    with service(root, False, executable=current) as (host, code, _), sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            page, errors = open_page(browser, host, code, 320, "Two visits")
            el = lambda name: page.locator("#" + name)
            expect(el("history")).to_contain_text("review matching keys")
            expect(el("history")).not_to_contain_text("exact match")
            el("run0").press("Enter")
            expect(page.get_by_text("Review matching keys.", exact=True)).to_be_visible()
            for key in ["export", "again", "verify"]:
                expect(el(key)).to_have_count(0)
            fit(page)
            el("reopen").press("Enter")
            el("v0").press("Enter")
            expect(el("showEarlier")).to_be_visible()
            expect(el("preview")).to_have_count(0)
            el("showEarlier").press("Enter")
            el("v2").press("Enter")
            stop(page)
            assert not errors, errors
        finally:
            browser.close()
    with service(root, False, executable=current) as (host, code, _):
        c = Checked(host, code)
        selected = dict(op="filter", expr=dict(op="notNull", args=[dict(column="subject")]))
        updated = c.transform(v, [selected, spread])
        assert rows(c, updated)["items"][0]["left"] == [3, 4]
        new = c.fit(updated, request)
        assert new["result"]["estimates"]["groups"]["all"]["sum"] == 1
        assert again(c, new)["verification"]["state"] == "exact match"
        diff = c.get(rp + "/compare?with=" + new["id"])
        assert diff["reviewKeys"] and diff["lineage"][0][-1]["reviewKeys"]
        assert (
            diff["before"] == run["result"]["estimates"] and diff["after"] == new["result"]["estimates"]
        )
        assert c.get(rp) == dict(run, reviewKeys=True)
        c.post("/datasets/" + v["dataset"] + "/revoke")
        for path in [rp, "/versions/" + updated["id"], "/runs/" + new["id"]]:
            c.get(path, expected=404)
        print(
            "Inspection at 320 pixels, explicit selection, original sum 3, new sum 1, replay and revocation checked"
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-key-upgrade-") as tmp:
        journey(Path(tmp) / "library", sys.argv[1], sys.argv[2])
