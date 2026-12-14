# SPDX-License-Identifier: Apache-2.0
"""Open a pre-correction result on the new build and require explicit review."""

import json
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from domain import col, source
from playwright.sync_api import expect, sync_playwright
from upgrade import migrate


def check(library, older, current):
    with service(library, executable=older) as (host, code, _):
        c = Client(host, code)
        v = source(c, [(200,)], [col("count", "int64", unit="1")])
        recipe = dict(
            method="distribution@1.0.0",
            response="count",
            operation="survival",
            distribution="pois",
            parameters=dict(mean=1),
            floatReview=True,
        )
        old = c.fit(v, recipe)
        assert old["result"]["diagnostics"][0]["value"] == 0

    migrate(library, older, current)
    with service(library, False, executable=current) as (host, code, _), sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 320, "height": 700})
            requests = []

            def on_request(route):
                req = route.request
                if urlsplit(req.url).netloc != host:
                    return route.abort()
                if req.method == "POST" and req.url.endswith("/jobs"):
                    requests.append(req.post_data_json)
                return route.continue_()

            page.route("**/*", on_request)
            page.goto("http://" + host + "/")
            page.get_by_label("Owner code").fill(code)
            page.keyboard.press("Enter")

            def press(key):
                page.locator("#" + key).press("Enter")

            press("dataset0")
            press("run0")
            main = page.locator("main")
            expect(main).to_contain_text("Retired calculation")
            expect(page.locator("#verify")).to_have_count(0)
            expect(page.locator("#again")).to_have_text("Review distribution@1.0.5")
            assert not requests
            press("again")
            expect(page.locator("#method")).to_have_value("distribution@1.0.5")
            expect(page.locator("#binary64")).not_to_be_checked()
            assert not requests
            replacement = json.loads(page.locator("#recipe").input_value())
            assert replacement["parameters"] == recipe["parameters"]
            page.locator("#binary64").check()
            press("preview")
            press("run")
            expect(main).to_contain_text("Below normal binary64 range", timeout=30000)
            expect(main).to_contain_text("-869.5303")
            assert len(requests) == 1 and requests[0]["method"] == "distribution@1.0.5"
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            press("reopen")
            expect(page.locator("#history")).to_contain_text("distribution@1.0.0")
            expect(page.locator("#history")).to_contain_text("distribution@1.0.5")
            print(
                "Old probability warning, manual replacement, retained history and keyboard operation passed"
            )
        finally:
            browser.close()


if __name__ == "__main__":
    old, new = (Path(x).resolve(strict=True) for x in sys.argv[1:])
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-retired-") as tmp:
        check(Path(tmp) / "lab", old, new)
