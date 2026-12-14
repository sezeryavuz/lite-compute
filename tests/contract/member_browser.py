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
        key("returnToStudy")
        expect(page.locator("#memberVisit")).to_be_focused()
        expect(page.locator("#memberNumber")).to_have_value("701")
        expect(page.locator("#observationWindow")).to_be_empty()
        # Changing the population page removes the original opener.
        # Return to a visible summary, never a different record's button.
        key("memberVisit")
        expect(page.locator("#recordHeading")).to_be_focused()
        key("memberBack")
        expect(page.locator("#memberPage")).to_have_text("141–160 of 176 matching records")
        key("returnToStudy")
        expect(page.locator("#inspectRecords > summary")).to_be_focused()
        expect(page.locator("#observationWindow")).to_be_empty()
        key("inspectRecords > summary")
        expect(page.locator("#recordHeading")).to_contain_text("1–8 of 701")
        expect(page.locator("#returnToStudy")).to_have_count(0)
        key("inspectRecords > summary")
        expect(page.locator("#observationWindow")).to_be_empty()
        sel.select_option("outside")
        expect(page.locator("#memberPage")).to_have_text("1–20 of 175 matching records")

        # The list must name the requested decision, use this run's
        # population and contain one strictly ascending page of ordinals.
        changes = [
            lambda p: p.update(kind="missing"),
            lambda p: p.update(version="Z" * 26),
            lambda p: p.update(count=p["count"] - 1),
            lambda p: p.update(total=p["total"] + 1),
            lambda p: p.update(step=1),
            lambda p: p.update(offset=1),
            lambda p: p.update(nextOffset=21),
            lambda p: p["items"].pop(),
            lambda p: p["items"].__setitem__(0, 0),
            lambda p: p["items"].__setitem__(0, p["items"][1]),
            lambda p: p["items"].__setitem__(1, "6"),
            lambda p: p["items"].__setitem__(-1, 702),
            lambda p: p.update(items=p["items"][::-1]),
        ]
        for change in changes:

            def substitute(route):
                assert urlsplit(route.request.url).netloc == host
                response = route.fetch(max_redirects=0)
                assert response.status == 200
                view = response.json()
                assert view["kind"] == "used" and view["total"] == 701
                change(view)
                route.fulfill(json=view)

            page.route("**/membership?kind=used&offset=0&limit=20", substitute, times=1)
            sel.select_option("used")
            expect(page.locator("#memberRows").get_by_role("alert")).to_contain_text("does not match")
            expect(page.locator("#memberVisit")).to_have_count(0)
            sel.select_option("selected")
            expect(page.locator("#memberPage")).to_have_text("1–20 of 526 matching records")
        sel.select_option("used")
        expect(page.locator("#memberPage")).to_have_text("1–20 of 350 matching records")
        print("Thirteen inconsistent membership pages withheld. Selection restored.")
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
