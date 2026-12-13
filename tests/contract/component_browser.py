"""Narrow operator selection with saved, still authorized studies."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from comparisons import welch
from playwright.sync_api import expect, sync_playwright
from transform import assay, assay_schema, clean


def inspect(page, host, code):
    errors = []

    def local(route):
        if urlsplit(route.request.url).netloc != host:
            errors.append("off-host request")
            return route.abort()
        return route.continue_()

    page.route("**/*", local)
    page.on("pageerror", lambda e: errors.append(e.name))
    page.on(
        "response", lambda r: errors.append(r.status) if r.status >= 400 and r.status != 401 else None
    )
    page.goto("http://" + host + "/")
    page.get_by_label("Owner code").fill(code)
    page.keyboard.press("Enter")

    def press(selector):
        target = page.locator(selector)
        expect(target).to_be_visible()
        target.focus()
        page.keyboard.press("Enter")

    expect(page.locator("#motion")).to_be_visible()
    expect(page.locator("#assay,#factor")).to_have_count(0)
    expect(page.locator("main")).to_contain_text("limited to exact CSV")
    press("#import")
    expect(page.locator("#reader option")).to_have_count(1)
    expect(page.locator("#reader")).to_have_value("csv@1.0.0")
    press("#home")
    press("#dataset0")
    press("#run0")
    expect(page.locator("main")).to_contain_text("still inspect the saved calculation")
    expect(page.locator("#verify,#inspectRecords")).to_have_count(0)
    expect(page.locator("#export")).to_be_enabled()
    press("#membership summary")
    expect(page.locator("#memberPage")).to_contain_text("7 matching records")
    expect(page.locator("#memberVisit")).to_have_count(0)
    press("#again")
    expect(page.locator("#assumptions")).to_contain_text("Statistics disabled by operator")
    expect(page.locator("#transform")).to_have_count(0)
    expect(page.locator("#preview")).to_be_hidden()
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors, errors


def main(root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        dataset = c.dataset("Synthetic source")
        original = c.upload(dataset, assay, assay_schema())
        c.fit(c.transform(original, clean), welch)
    with service(root, False, extra=("--components=core",)) as (host, code, _), sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 320, "height": 720}, color_scheme="dark")
            inspect(page, host, code)
        finally:
            browser.close()
    print("Keyboard review of retained estimates, membership and exact-only import at 320 px passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-selection-") as tmp:
        main(Path(tmp) / "library")
