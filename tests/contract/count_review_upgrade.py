"""Preserve a historical verdict and warn before a researcher relies on it."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from count_replay import changed_run
from playwright.sync_api import expect, sync_playwright
from quantiles import probabilities


def save(c):
    v = probabilities(c, [0.5] * 41)
    recipe = dict(
        method="distribution@1.0.5",
        floatReview=True,
        response="target",
        distribution="binom",
        operation="quantile",
        parameters=dict(n=99, probability=0.5),
    )
    original = c.fit(v, recipe)
    package = c.export(original)
    old = changed_run(c, v, package, 49, math.ulp(49.0), 40)
    assert old["verification"]["state"] == "within tolerance"
    return v, old, package


def check(library, old, new):
    with service(library, executable=old) as (host, code, _):
        v, saved, package = save(Client(host, code))
    with service(library, False, executable=new) as (host, code, _), sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 320, "height": 710})
            sent = []

            def intercept(route):
                req = route.request
                if urlsplit(req.url).netloc != host:
                    return route.abort()
                if req.method == "POST" and req.url.endswith(("/jobs", "/replays")):
                    sent.append(req.method)
                return route.continue_()

            page.route("**/*", intercept)
            page.goto("http://" + host + "/")
            page.get_by_label("Owner code").fill(code)
            page.keyboard.press("Enter")
            page.locator("#dataset0").press("Enter")
            expect(page.locator("#history")).to_contain_text("Review the original transfer")
            expect(page.locator("#history")).not_to_contain_text("within tolerance")
            page.locator("#run0").press("Enter")
            main = page.locator("main")
            expect(main).to_contain_text("Review the original transfer")
            expect(main).to_contain_text("integer cutoffs")
            expect(main).not_to_contain_text("Fresh replay · within tolerance")
            assert not sent and page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        finally:
            browser.close()
    with service(library, False, executable=new) as (host, code, _):
        c = Client(host, code)
        assert c.get("/runs/" + saved["id"]) == saved
        history = c.get("/runs?dataset=" + v["dataset"])["items"]
        assert len(history) == 2 and history[0]["id"] == saved["id"]
        assert history[0]["reviewTransfer"] and history[0]["verification"] == "within tolerance"
        assert "reviewTransfer" not in history[1]
        current = changed_run(c, v, package, 49, math.ulp(49.0), 40)
        assert current["verification"]["state"] == "different"
        assert current["verification"]["diagnostics"]["sample"][0]["rule"] == "exact count"
        assert c.get("/runs/" + saved["id"]) == saved
        history = c.get("/runs?dataset=" + v["dataset"])["items"]
        assert [item["id"] for item in history if item.get("reviewTransfer")] == [saved["id"]]
        print(
            "Preserved old verdict, visible review notice, exact new comparison and no automatic replay"
        )


if __name__ == "__main__":
    older, candidate = [Path(a).resolve(strict=True) for a in sys.argv[1:]]
    assert older != candidate
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-replay-count-") as d:
        check(Path(d) / "lab", older, candidate)
