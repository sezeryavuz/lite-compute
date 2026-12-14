"""Upgrade calculations that reused a label for a second measurement."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
import time
from pathlib import Path

from ancestry import rows
from client import Client, service
from domain import close
from interface import Checked
from playwright.sync_api import expect, sync_playwright
from unit_labels import check, keep, original, request, source
from unit_labels_browser import convert, fit, open_page
from upgrade import again


def withheld(response):
    assert response["error"]["code"] == "UNIT_REVIEW"


def total(r):
    return r["result"]["estimates"]["groups"]["all"]["sum"]


def journey(library, older, current):
    with service(library, executable=older) as (host, code, _):
        c = Client(host, code)
        v = source(c)
        first = c.transform(v, original[:1])
        bad = c.transform(first, original[1:])
        r = c.fit(bad, request)
        assert total(r) == 4892
        copied = again(c, r)
        assert copied["verification"]["state"] == "exact match"
        files, sums = c.export(r)
        rp = "/runs/" + r["id"]
        body = dict(mode="receipt", audience="lab")
        _, hdr = c.call("POST", rp + "/exports/preview", body)
        ticket = c.post(rp + "/exports", body, match=hdr["ETag"])
        assert c.get("/exports/" + ticket["id"] + "/manifest")["mode"] == "receipt"
    with service(library, False, executable=current) as (host, code, _):
        checked = Checked(host, code)
        c = Client(host)
        c.headers = checked.headers
        assert checked.get("/versions/" + v["id"]) == v
        for prior in [bad, first]:
            path = "/versions/" + prior["id"]
            assert checked.get(path) == dict(prior, reviewUnits=True)
            assert rows(c, prior)["items"]
            withheld(c.post(path + "/preview", request, expected=422))
            withheld(c.post(path + "/jobs", request, match='"invalid"', expected=422))
            c.transform(prior, [dict(op="sort", keys=["key"])], error="UNIT_REVIEW")
        for result in [r, copied]:
            assert checked.get("/runs/" + result["id"]) == dict(result, reviewUnits=True)
        versions = "/datasets/" + v["dataset"] + "/versions"
        for suffix in ["", "?view=summary"]:
            assert [w.get("reviewUnits", False) for w in checked.get(versions + suffix)["items"]] == [
                True,
                True,
                False,
            ]
        assert all(item["reviewUnits"] for item in checked.get("/runs")["items"])
        for mode in ["receipt", "recipe", "full"]:
            withheld(c.post(rp + "/exports/preview", dict(body, mode=mode), expected=422))
        c.get("/exports/" + ticket["id"] + "/manifest", expected=403)
        grant = c.post(
            "/clients", dict(datasets=[v["dataset"]], grants=["run:read"], expires=int(time.time()) + 300)
        )
        withheld(Client(host, bearer=grant["token"]).get(rp, expected=422))
        Client(host).get(rp, expected=401)
        withheld(c.post(rp + "/replays/preview", expected=422))
        c.replay(bad, (files, sums), bad="UNIT_REVIEW")
        archive = dict(
            manifest=json.loads(files["manifest.json"]),
            plan=json.loads(files["recipe.json"]),
            reference=json.loads(files["result.json"]),
            environment=json.loads(files["environment.json"]),
            checksums=sums,
        )
        withheld(c.post("/replays/inspect", archive, expected=422))
        print("Earlier versions, runs and receipt scopes checked with no saved field changed")
    with service(library, False, executable=current) as (host, code, _), sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            page, errors = open_page(browser, host, code, 320)
            el = lambda name: page.locator("#" + name)
            expect(el("history")).to_contain_text("review shared unit labels")
            expect(el("history")).not_to_contain_text("exact match")
            el("run0").press("Enter")
            expect(page.get_by_text("Review shared unit labels.", exact=True)).to_be_visible()
            for key in ["export", "again", "verify"]:
                expect(el(key)).to_have_count(0)
            fit(page)
            el("reopen").press("Enter")
            el("v0").press("Enter")
            expect(el("preview")).to_have_count(0)
            el("showEarlier").press("Enter")
            el("v2").press("Enter")
            repaired = convert(page, host)
            assert not errors, errors
        finally:
            browser.close()
    with service(library, False, executable=current) as (host, code, _):
        checked = Checked(host, code)
        c = Client(host)
        c.headers = checked.headers
        check(c, repaired)
        replacement = checked.transform(v, keep)
        assert replacement["table"]["typed"] == repaired["table"]["typed"]
        new = c.fit(repaired, request)
        close(total(new), 26.42)
        assert again(c, new)["verification"]["state"] == "exact match"
        change = checked.get(rp + "/compare?with=" + new["id"])
        assert change["reviewUnits"] and change["lineage"][0][-1]["reviewUnits"]
        assert (
            change["before"] == r["result"]["estimates"] and change["after"] == new["result"]["estimates"]
        )
        assert c.get(rp) == dict(r, reviewUnits=True)
        c.post("/datasets/" + v["dataset"] + "/revoke")
        for path in [rp, "/versions/" + bad["id"], "/runs/" + new["id"]]:
            c.get(path, expected=404)
        print(
            "Old sum 4892 held. New sum 26.42 m, exact fresh replay, advisory comparison and withdrawal checked"
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-unit-upgrade-") as tmp:
        journey(Path(tmp) / "library", sys.argv[1], sys.argv[2])
