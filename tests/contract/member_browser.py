# SPDX-License-Identifier: Apache-2.0
"""Follow an excluded ordinal beyond the first 64 examples, using only local pages."""

import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from membership import sample
from playwright.sync_api import expect, sync_playwright


def test(browser, root):
    with service(root) as (host, code, _):
        sample(Client(host, code))
    with service(root, False) as (host, code, _):
        page = browser.new_page(viewport={"width": 320, "height": 700})
        errors = []

        def local(route):
            if urlsplit(route.request.url).netloc != host:
                errors.append("unexpected origin")
                return route.abort()
            return route.continue_()

        page.route("**/*", local)
        page.on("pageerror", lambda e: errors.append(e.name))
        page.goto("http://" + host + "/")
        page.get_by_label("Owner code").fill(code)
        page.keyboard.press("Enter")

        def key(selector):
            page.locator("#" + selector).press("Enter")

        key("dataset0")
        key("run0")
        key("membership > summary")
        expect(page.locator("#memberPage")).to_have_text("1–20 of 350 matching records")
        sel = page.locator("#membershipKind")
        sel.select_option("missing")
        expect(page.locator("#memberPage")).to_have_text("1–20 of 176 matching records")
        for i in range(1, 9):
            key("memberNext")
            expect(page.locator("#memberPage")).to_have_text(
                f"{20 * i + 1}–{min(20 * i + 20, 176)} of 176 matching records"
            )
            expect(page.locator("#memberPage")).to_be_focused()
        assert not page.locator("#memberNext").count()
        page.locator("#memberNumber").select_option("701")
        key("memberVisit")
        expect(page.locator("#recordHeading")).to_contain_text("701–701 of 701")
        expect(page.locator("#observationWindow")).to_contain_text("blank")
        key("memberBack")
        expect(page.locator("#memberPage")).to_have_text("141–160 of 176 matching records")
        sel.select_option("outside")
        expect(page.locator("#memberPage")).to_have_text("1–20 of 175 matching records")
        key("membership > summary")
        expect(page.locator("#memberRows")).to_be_empty()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors
        page.close()
    print(
        "Keyboard pagination, focus, source record 701, selection change and closing private lists passed at 320 px"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-sets-") as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            test(browser, Path(tmp) / "library")
        finally:
            browser.close()
