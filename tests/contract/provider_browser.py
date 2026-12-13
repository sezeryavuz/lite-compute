# SPDX-License-Identifier: Apache-2.0
"""Exercise write-only synthetic credentials, session revocation and offline settings."""

from base64 import b64encode
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from uuid import uuid4

from client import service
from playwright.sync_api import expect, sync_playwright


def run():
    with TemporaryDirectory(prefix="lite-compute-dev-browser-") as tmp, sync_playwright() as pw:
        root = Path(tmp) / "library"
        browser = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        canary = uuid4().hex
        encoded = b64encode(canary.encode()).decode()
        captures = []
        with service(root, extra=["--simulate-providers"]) as (host, code, _):
            page = browser.new_page()
            page.set_default_timeout(6000)

            def handle(route):
                url = route.request.url
                captures.append(url)
                if urlsplit(url).netloc != host:
                    return route.abort()
                route.continue_()

            page.route("**/*", handle)
            page.on("console", lambda m: captures.append(m.text))
            page.on("pageerror", lambda e: captures.append(str(e)))
            page.goto("http://" + host + "/")
            page.get_by_label("Owner code").fill(code)
            page.keyboard.press("Enter")
            page.locator("#settings").click()
            expect(page.locator("#secret")).to_be_visible()
            page.locator("#secret").fill(canary)
            page.locator("#credential").click()
            expect(page.locator("#remove")).to_be_visible()
            expect(page.locator("#secret")).to_have_value("")
            page.locator("#test").click()
            expect(page.locator("#send")).to_be_visible()
            page.locator("#send").click()
            expect(page.get_by_text("Reachable", exact=True)).to_be_visible()
            page.locator("#remove").click()
            expect(page.locator("#connect")).to_be_visible()
            captures.append(page.content())
            captures.append(
                page.evaluate("JSON.stringify([localStorage,sessionStorage,document.cookie])")
            )
            page.locator("#exit").click()
        browser.close()
        for f in root.rglob("*"):
            if f.is_file():
                assert all(x.encode() not in f.read_bytes() for x in (canary, encoded))
        assert all(canary not in s and encoded not in s for s in captures)
        assert not any(x.startswith("http") and urlsplit(x).netloc != host for x in captures)
        print("synthetic browser canary and local request boundary passed")


if __name__ == "__main__":
    run()
