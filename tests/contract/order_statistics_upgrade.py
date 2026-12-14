"""Inspect earlier flags and derived measurements across a replacement."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
import time
from pathlib import Path

from ancestry import rows
from client import Client, service
from domain import col, source
from interface import Checked
from order_cases import samples
from playwright.sync_api import expect, sync_playwright
from reductions import aggregate, group
from review_record import review_record, review_screen
from unit_labels_browser import fit, open_page
from upgrade import again

before = "describe@1.0.1"
after = "describe@1.0.2"
title = "Grouped spread"
column = col("x", "int64", unit="m")
sort = dict(op="sort", keys=["g"])
step = group(aggregate("iqr"), aggregate("mad"))
request = dict(method="moments@1.0.0", response="iqr", floatReview=True)


def study(root, older):
    with service(root, executable=older) as (host, code, _):
        c = Client(host, code)
        v = source(c, [(x,) for x in samples["middle_positive1"]["source"]], [column])
        run = c.fit(v, dict(method=before, response="x", floatReview=True))
        g = run["result"]["estimates"]["groups"]["all"]
        assert (g["iqr"], g["mad"], g["outside"]) == (1, 1, 2)
        return v, run, c.export(run)


def direct(root, older, current):
    v, run, export = study(root, older)
    with service(root, False, executable=current) as (host, code, _):
        c = Client(host, code)
        fresh = review_record(c, v, run, export, after)
        g = fresh["result"]["estimates"]["groups"]["all"]
        assert (g["iqr"], g["mad"], g["outside"]) == (1.25, 0.5, 1)
        assert [d["record"] for d in fresh["result"]["diagnostics"] if d["outside"]] == [1]
        assert run["result"]["hashes"]["diagnostics"] != fresh["result"]["hashes"]["diagnostics"]
        assert (
            run["environment"]["implementations"]["parser"]
            == fresh["environment"]["implementations"]["parser"]
        )
    print("Retired description and export intact. Reviewed IQR, MAD and flags corrected and replayed")


def held(reply):
    assert reply["error"]["code"] == "SPREAD_REVIEW", reply["error"]["code"]


def warning(root, current):
    with service(root, False, executable=current) as (host, code, _), sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            page, errors = open_page(browser, host, code, 320, title)
            el = lambda k: page.locator("#" + k)
            expect(el("history")).to_contain_text("review grouped spread")
            expect(el("history")).not_to_contain_text("exact match")
            el("run0").press("Enter")
            notice = page.get_by_text("Review grouped spread.", exact=True)
            expect(notice).to_be_visible()
            for name in ["export", "again", "verify"]:
                expect(el(name)).to_have_count(0)
            fit(page)
            el("reopen").press("Enter")
            el("v0").press("Enter")
            expect(el("showEarlier")).to_be_visible()
            expect(notice).to_be_visible()
            expect(el("preview")).to_have_count(0)
            fit(page)
            el("showEarlier").press("Enter")
            el("v3").press("Enter")
            expect(el("transform")).to_be_visible()
            expect(notice).to_have_count(0)
            assert not errors, errors
        finally:
            browser.close()


def derived(root, older, current):
    with service(root, executable=older) as (host, code, _):
        c = Client(host, code)
        data = [("sample", x) for x in samples["boundary_positive1"]["source"]]
        v = source(c, data, [col("g", "id"), column], title)
        stable = c.transform(v, [group(aggregate("mean"), aggregate("count"))])
        previous = c.transform(v, [step])
        assert previous["transform"]["steps"] == [step]
        assert previous["table"]["sample"] == [["sample", 0, 0.5]]
        copied = c.transform(previous, [sort])
        run = c.fit(copied, request)
        assert run["result"]["estimates"]["groups"]["all"]["sum"] == 0
        assert again(c, run)["verification"]["state"] == "exact match"
        files, sums = c.export(run)
        rp = "/runs/" + run["id"]
        body = dict(mode="receipt", audience="lab")
        _, h = c.call("POST", rp + "/exports/preview", body)
        ticket = c.post(rp + "/exports", body, match=h["ETag"])
        export = "/exports/" + ticket["id"]
        assert c.get(export + "/manifest")["mode"] == "receipt"
    with service(root, False, executable=current) as (host, code, _):
        checked = Checked(host, code)
        c = Client(host)
        c.headers = checked.headers
        for allowed in [v, stable]:
            assert checked.get("/versions/" + allowed["id"]) == allowed
        for withheld in [previous, copied]:
            path = "/versions/" + withheld["id"]
            assert checked.get(path) == dict(withheld, reviewSpread=True)
            assert rows(c, withheld)["items"][0]["values"] == ["sample", 0, 0.5]
            c.transform(withheld, [sort], error="SPREAD_REVIEW")
            held(c.post(path + "/preview", request, expected=422))
            held(c.post(path + "/jobs", request, match='"invalid"', expected=422))
        link = dict(op="join", keys={"g": "g"}, how="left", cardinality="1:1", prefix="r_")
        c.transform(stable, [link], right=previous["id"], error="SPREAD_REVIEW")
        for suffix in ["", "?view=summary"]:
            entries = checked.get("/datasets/" + v["dataset"] + "/versions" + suffix)["items"]
            assert [item.get("reviewSpread", False) for item in entries] == [True, True, False, False]
        assert checked.get(rp) == dict(run, reviewSpread=True)
        history = checked.get("/runs?dataset=" + v["dataset"])["items"]
        assert len(history) == 2 and all(r["reviewSpread"] for r in history)
        for mode in ["receipt", "recipe", "full"]:
            held(c.post(rp + "/exports/preview", dict(body, mode=mode), expected=422))
        for suffix in ["/manifest", "/parts/checksums.sha256"]:
            c.get(export + suffix, expected=403)
        grant = c.post(
            "/clients", dict(grants=["run:read"], datasets=[v["dataset"]], expires=int(time.time()) + 300)
        )
        held(Client(host, bearer=grant["token"]).get(rp, expected=422))
        Client(host).get(rp, expected=401)
        held(c.post(rp + "/replays/preview", expected=422))
        c.replay(copied, (files, sums), bad="SPREAD_REVIEW")
        inspection = dict(
            manifest=json.loads(files["manifest.json"]),
            plan=json.loads(files["recipe.json"]),
            reference=json.loads(files["result.json"]),
            environment=json.loads(files["environment.json"]),
            checksums=sums,
        )
        held(c.post("/replays/inspect", inspection, expected=422))
        print(
            "Earlier spread and descendant readable, both inputs, all exports, tickets, replay and limited client held"
        )
    warning(root, current)
    with service(root, False, executable=current) as (host, code, _):
        c = Checked(host, code)
        c.transform(stable, [sort])
        c.transform(v, [dict(step, orderRule="type7@1")], error="SPREAD_REVIEW")
        corrected = c.transform(v, [step])
        assert corrected["transform"]["steps"] == [dict(step, orderRule="type7@2")]
        (record,) = corrected["table"]["quality"]["history"]
        assert record["version"] == "1.6.0" and record["orderRule"] == "type7@2"
        assert corrected["table"]["sample"] == [["sample", 0.5, 0.5]]
        rebuilt = c.transform(corrected, [sort])
        updated = c.fit(rebuilt, request)
        assert updated["result"]["estimates"]["groups"]["all"]["sum"] == 0.5
        assert again(c, updated)["verification"]["state"] == "exact match"
        diff = c.get(rp + "/compare?with=" + updated["id"])
        assert diff["reviewSpread"] and diff["lineage"][0][-1]["reviewSpread"]
        assert not diff["lineage"][1][-1].get("reviewSpread")
        assert (
            diff["before"] == run["result"]["estimates"]
            and diff["after"] == updated["result"]["estimates"]
        )
        assert c.get(rp) == dict(run, reviewSpread=True)
        c.post("/datasets/" + v["dataset"] + "/revoke")
        for path in [rp, "/versions/" + corrected["id"], "/runs/" + updated["id"]]:
            c.get(path, expected=404)
    print(
        "320 px keyboard review, unaffected mean, recomputed spread, exact replay, comparison and revocation passed"
    )


if __name__ == "__main__":
    older, current = [Path(x).resolve(strict=True) for x in sys.argv[1:]]
    assert older != current
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-spread-") as temp:
        base = Path(temp)
        direct(base / "raw", older, current)
        derived(base / "derived", older, current)
        study(base / "screen", older)
        review_screen(
            base / "screen",
            current,
            before,
            after,
            "Rounding could change the interquartile range",
            "unrounded values",
            design=False,
            cells=("1.25", "0.5"),
        )
        print("Reviewed replacement by keyboard at 320 px")
