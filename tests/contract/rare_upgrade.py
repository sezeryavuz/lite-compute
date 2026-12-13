"""Compare archived 1.0.0 rank and contingency results with a fresh calculation."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from comparisons import rows
from domain import col, independent, references, source
from playwright.sync_api import expect, sync_playwright


def original(c):
    req = dict(response="y", group="g", contrast=["A", "B"], design=independent, floatReview=True)
    ranks = rows(c, [("A" if i < 980 else "B", i) for i in range(1960)])
    pairs = source(
        c,
        [(i, "B", 0) for i in range(1950)] + [(i, "A", i + 1) for i in range(1950)],
        [col("id", "id"), col("g", "text"), col("y", "int64", unit="1")],
    )
    table = rows(c, [("A", 0)] * 525 + [("B", 1)] * 525)
    cases = [
        (ranks, "mann_whitney", "rankU980", req),
        (
            pairs,
            "signed_rank",
            "rankSigned1950",
            dict(req, design=dict(independent, kind="paired", visit="g"), precision=0, symmetry=True),
        ),
        (table, "fisher", "fixed525", dict(req, event="1", fixedMargins=True)),
    ]
    records = []
    for version, method, ref, spec in cases:
        run = c.fit(version, dict(spec, method=method + "@1.0.0"))
        records.append((version, method, ref, run, c.export(run)))
    return records


def inspect(root, old, new):
    with service(root, executable=old) as (host, code, _):
        records = original(Client(host, code))
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        for version, method, ref, saved, package in records:
            path = "/runs/" + saved["id"]
            assert c.get(path) == saved
            assert c.post(path + "/replays/preview", expected=422)["error"]["code"] == "BLOCKED"
            c.replay(version, package, bad="BLOCKED")
            resource = "/versions/" + version["id"]
            assert (
                c.post(resource + "/preview", saved["recipe"], expected=422)["error"]["code"] == "METHOD"
            )
            req = dict(saved["recipe"], method=method + "@1.0.1")
            updated = c.fit(version, req)
            assert c.get(path) == saved and saved["id"] != updated["id"]
            estimates = updated["result"]["estimates"]
            assert estimates["p"] is None and abs(estimates["logP"] - references[ref][1]) <= 1e-6
            assert c.replay(version, c.export(updated))["verification"]["state"] == "exact match"


def screen(root, old, new):
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        table = rows(c, [("A", 0)] * 525 + [("B", 1)] * 525)
        spec = dict(
            method="fisher@1.0.0",
            response="y",
            group="g",
            contrast=["A", "B"],
            design=independent,
            event="1",
            fixedMargins=True,
        )
        c.fit(table, spec)
    with service(root, False, executable=new) as (host, code, _), sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 320, "height": 720})
            actions = []

            def intercept(route):
                req = route.request
                if urlsplit(req.url).netloc != host:
                    return route.abort()
                if req.method == "POST" and req.url.endswith("/jobs"):
                    actions.append(req.post_data_json)
                route.continue_()

            page.route("**/*", intercept)
            page.goto("http://" + host + "/")
            page.get_by_label("Owner code").fill(code)
            page.keyboard.press("Enter")

            def press(key):
                page.locator("#" + key).press("Enter")

            press("dataset0")
            press("run0")
            main = page.locator("main")
            expect(main).to_contain_text("could lose a tail")
            expect(page.locator("#verify")).to_have_count(0)
            expect(page.locator("#again")).to_have_text("Review fisher@1.0.1")
            press("again")
            expect(page.locator("#method")).to_have_value("fisher@1.0.1")
            expect(page.locator("#designReview")).not_to_be_checked()
            assert not actions
            page.locator("#designReview").check()
            press("preview")
            press("run")
            expect(main).to_contain_text("log p = -723.4071", timeout=30000)
            assert [action["method"] for action in actions] == ["fisher@1.0.1"]
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            press("reopen")
            for version in (0, 1):
                expect(page.locator("#history")).to_contain_text("fisher@1.0." + str(version))
        finally:
            browser.close()


if __name__ == "__main__":
    earlier, current = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert earlier != current
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-rare-") as tmp:
        inspect(Path(tmp) / "old", earlier, current)
        print(
            "Three archived results readable, old versions blocked, three corrected replays matched",
            flush=True,
        )
        screen(Path(tmp) / "browser", earlier, current)
        print("Historical Fisher warning and explicit replacement confirmed by keyboard")
