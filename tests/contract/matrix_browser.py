# SPDX-License-Identifier: Apache-2.0
"""Review every pair and page through the common-mask ranks with a keyboard."""

import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from domain import references
from matrix import matrix
from playwright.sync_api import expect, sync_playwright


def exercise(browser, root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        v, _ = matrix(c)
        c.fit(
            v,
            dict(
                method="spearman@1.0.1",
                columns=["x", "y", "z"],
                floatReview=True,
                missing="complete_cases",
            ),
        )
    with service(root, False) as (host, code, _):
        page = browser.new_page(viewport={"width": 320, "height": 760})
        errors = []

        def route(req):
            if urlsplit(req.request.url).netloc != host:
                errors.append("unexpected origin")
                return req.abort()
            return req.continue_()

        page.route("**/*", route)
        page.on("pageerror", lambda e: errors.append(e.name))
        page.goto("http://" + host + "/")
        page.get_by_label("Owner code").fill(code)
        page.keyboard.press("Enter")

        def press(key):
            page.locator("#" + key).press("Enter")

        press("dataset0")
        press("run0")
        expect(page.locator("main")).to_contain_text("Ranks that differ")
        expect(page.locator("main")).to_contain_text("reverse the second ranking")
        pair = page.get_by_label("Horizontal and vertical variables")
        expect(pair).to_have_value("0")
        pair.press("y")
        expect(pair).to_have_value("2")
        expect(page.locator("#pairPlot")).to_contain_text("Horizontal · y · average rank")
        expect(page.locator("#pairPlot")).to_contain_text("Vertical · z · average rank")
        page.locator("#diagnose>summary").press("Enter")
        page.locator("#position").fill("41")
        press("readPage")
        expect(page.locator("#pairPage circle")).to_have_count(8)
        expect(page.locator("#diagnosticPosition")).to_be_focused()
        option = page.get_by_label("Source of a diagnostic row")
        expect(option).to_have_value("44")
        expect(option.locator("option").first).to_have_text("Position 41 · record 44")
        # Native select navigation differs on macOS. Choose the label
        # before activating the associated button with the keyboard.
        option.select_option(label="Position 48 · record 51")
        expect(option).to_have_value("51")
        press("detailSource")
        expect(page.locator("#recordHeading")).to_be_focused()
        expect(page.locator("#recordNumber")).to_have_value("51")
        press("inspectRecords>summary")
        option.select_option(label="Position 41 · record 44")
        press("detailSource")
        expect(page.locator("#recordHeading")).to_be_focused()
        expect(page.locator("#recordNumber")).to_have_value("44")
        press("inspectRecords>summary")
        pair.select_option("1")
        expect(pair).to_have_value("1")
        expect(page.locator("#pairPage")).to_contain_text("Horizontal · x · average rank")
        page.locator("#pairPage summary").press("Enter")
        expected = references["matrixRanks"]
        for i, row in enumerate(page.locator("#pairPage tbody tr").all(), 40):
            assert list(map(float, row.locator("td").all_text_contents())) == [
                i + 4,
                expected[3 * i],
                expected[3 * i + 2],
            ]
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors
        page.close()
    print("All three plot pairs, last diagnostic page and full-sample tied ranks passed at 320 pixels")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-matrix-") as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            exercise(browser, Path(tmp) / "library")
        finally:
            browser.close()
