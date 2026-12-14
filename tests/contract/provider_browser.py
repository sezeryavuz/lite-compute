# SPDX-License-Identifier: Apache-2.0
"""Exercise write-only synthetic credentials, session revocation and offline settings."""

import sqlite3
import time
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

            def storage():
                captures.append(page.content())
                captures.append(
                    page.evaluate("""async () => JSON.stringify([
                  location.href,history.state,localStorage,sessionStorage,document.cookie,
                  await caches.keys(),await indexedDB.databases(),
                  (await navigator.serviceWorker.getRegistrations()).map(s=>s.scope),
                  performance.getEntriesByType('resource').map(r=>r.name)
                ])""")
                )
                assert page.evaluate("""async () => localStorage.length===0 &&
                  sessionStorage.length===0 && document.cookie==='' &&
                  (await caches.keys()).length===0 && (await indexedDB.databases()).length===0 &&
                  (await navigator.serviceWorker.getRegistrations()).length===0""")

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
            assert not any("/api/v1/providers/" in s for s in captures)
            page.locator("#secret").fill(canary[:10])
            page.locator("#credential").click()
            expect(page.get_by_role("alert")).to_contain_text("PROFILE")
            expect(page.locator("#secret")).to_have_value("")
            storage()
            expect(page.locator("main")).to_contain_text("16 to 512 visible ASCII characters")
            page.locator("#secret").fill(canary + " ")
            with page.expect_response(lambda response: response.url.endswith("/credentials")) as reply:
                page.locator("#credential").click()
            assert reply.value.status == 422
            expect(page.locator("#secret")).to_have_value("")
            storage()
            page.locator("#secret").fill(canary)
            old = page.locator("#secret").element_handle()
            page.locator("#home").click()
            expect(page.locator("#secret")).to_have_count(0)
            assert old.evaluate("el=>el.value") == ""
            page.locator("#settings").click()
            page.locator("#secret").fill(canary)
            page.locator("#credential").click()
            expect(page.locator("#remove")).to_be_visible()
            expect(page.locator("#secret")).to_have_value("")
            expect(page.locator("#find")).to_have_count(0)
            storage()
            page.locator("#test").click()
            expect(page.locator("#send")).to_be_visible()
            expect(page.locator("#confirmRemote")).to_contain_text("local fixture")
            assert not any(s.endswith("/tests") for s in captures)
            page.locator("#send").click()
            expect(page.get_by_text("Reachable", exact=True)).to_be_visible()
            page.locator("#remove").click()
            expect(page.locator("#connect")).to_be_visible()
            storage()
            page.locator("#connect").click()
            page.locator("#term").fill("synthetic")
            page.locator("#find").click()
            expect(page.locator("#confirmRemote")).to_contain_text("anonymous")
            assert not any(s.endswith("/searches") for s in captures)
            # Respect the installation pace between the test and the next send.
            time.sleep(1.32)
            page.locator("#send").click()
            expect(page.locator("#hits")).to_contain_text("Synthetic measurements")
            page.locator("#hit-0-0").click()
            expect(page.locator("#hits")).to_contain_text("example.csv")
            page.locator("#acquire").click()
            expect(page.get_by_role("alert")).to_contain_text("Review the rights")
            assert not any(s.endswith("/fetches") for s in captures)
            storage()
            page.locator("#exit").click()
            expect(page.locator("#pair")).to_be_visible()
            storage()
        page.close()
        assert not any(x.startswith("http") and urlsplit(x).netloc != host for x in captures)
        # Damage only the stopped temporary fixture. Its owner can still
        # inspect configured ceilings and work locally, without a false balance.
        with sqlite3.connect(root / "catalog.sqlite") as db:
            assert db.execute("UPDATE ledger SET time=0").rowcount > 0
        with service(root, fresh=False, extra=["--simulate-providers"]) as (host, code, _):
            blocked = browser.new_page(viewport={"width": 320, "height": 720})
            blocked.set_default_timeout(6500)
            attempted = []

            def only_local(route):
                u = urlsplit(route.request.url)
                if u.netloc != host or "/providers/" in u.path:
                    attempted.append(u.path)
                    route.abort()
                else:
                    route.continue_()

            blocked.route("**/*", only_local)
            blocked.goto("http://" + host + "/")
            blocked.get_by_label("Owner code").fill(code)
            blocked.keyboard.press("Enter")
            blocked.locator("#settings").click()
            warning = blocked.locator("#budgetFigures")
            expect(warning).to_contain_text("Usage is unknown")
            expect(warning).not_to_contain_text("attempts left")
            expect(blocked.locator("#connect,#test,#secret,#find,#send")).to_have_count(0)
            blocked.get_by_role("button", name="Refresh local usage").press("Enter")
            expect(blocked.locator("#budgetCheck")).to_contain_text("Usage is unknown")
            assert blocked.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not attempted
        browser.close()
        for f in root.rglob("*"):
            if f.is_file():
                assert all(x.encode() not in f.read_bytes() for x in (canary, encoded))
        assert all(canary[:10] not in s and encoded not in s for s in captures)
        print("synthetic browser canary and local request boundary passed")


if __name__ == "__main__":
    run()
