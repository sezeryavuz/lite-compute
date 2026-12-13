"""Two-build evidence for retired results in a private, disposable library."""

# SPDX-License-Identifier: Apache-2.0
from urllib.parse import urlsplit

from client import service
from playwright.sync_api import expect, sync_playwright


def review_record(c, version, saved, package, replacement):
    path = "/runs/" + saved["id"]
    assert c.get(path) == saved
    assert c.post(path + "/replays/preview", expected=422)["error"]["code"] == "BLOCKED"
    c.replay(version, package, bad="BLOCKED")
    resource = "/versions/" + version["id"]
    assert c.post(resource + "/preview", saved["recipe"], expected=422)["error"]["code"] == "METHOD"
    req = dict(saved["recipe"], method=replacement)
    updated = c.fit(version, req)
    assert c.get(path) == saved and saved["id"] != updated["id"]
    assert c.export(saved) == package
    assert c.replay(version, c.export(updated))["verification"]["state"] == "exact match"
    return updated


def review_screen(root, new, retired, replacement, warning, answer):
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
            expect(main).to_contain_text(warning)
            expect(page.locator("#verify")).to_have_count(0)
            expect(page.locator("#again")).to_have_text("Review " + replacement)
            press("again")
            expect(page.locator("#method")).to_have_value(replacement)
            expect(page.locator("#designReview")).not_to_be_checked()
            assert not actions
            if page.locator("#binary64").count():
                expect(page.locator("#binary64")).not_to_be_checked()
                page.locator("#binary64").check()
            page.locator("#designReview").check()
            press("preview")
            press("run")
            expect(main).to_contain_text(answer, timeout=30000)
            assert [action["method"] for action in actions] == [replacement]
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            press("reopen")
            for version in (retired, replacement):
                expect(page.locator("#history")).to_contain_text(version)
        finally:
            browser.close()
