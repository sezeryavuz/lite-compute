"""Exercise owner actions in a private library with synthetic rows only."""

# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from client import Client, service, sha
from motion import raw, recipe, schema
from playwright.sync_api import expect, sync_playwright


def run(browser, root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        ds = c.dataset("Motion")
        version = c.upload(ds, raw, schema)
        r = c.fit(version, recipe)
        other = c.dataset("Withdrawal test")
        c.upload(other, raw, schema)
        page = browser.new_page(viewport={"width": 640, "height": 800})
        page.set_default_timeout(8000)
        site = "http://" + host
        errors = []
        urls = []

        def local(route):
            url = route.request.url
            if urlsplit(url).netloc != host:
                errors.append("external request")
                return route.abort()
            urls.append(url)
            route.continue_()

        def fit():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        def press(name):
            b = page.get_by_role("button", name=name, exact=True)
            b.focus()
            page.keyboard.press("Enter")

        page.context.add_cookies(
            [
                dict(
                    name="lc_session",
                    value=c.headers["Cookie"].split("=", 1)[1],
                    url=site,
                    httpOnly=True,
                    sameSite="Strict",
                )
            ]
        )
        page.route("**/*", local)
        page.on("pageerror", lambda e: errors.append(e.name))
        page.goto(site + "/")
        press("Settings")
        press("Storage")
        expect(page.locator("#space")).to_contain_text("Last backup")
        fit()
        database = root / "catalog.sqlite"
        prior = sha(database.read_bytes())
        press("Preview cleanup")
        expect(page.locator("#sweep")).to_contain_text("No eligible items.")
        assert sha(database.read_bytes()) == prior
        press("Clients")
        page.get_by_role("button", name="Motion · " + ds[:8]).click()
        press("Issue token")
        expect(page.get_by_role("alert")).to_contain_text("Confirm")
        page.locator("#approveGrant").check()
        press("Issue token")
        input_field = page.locator("#grantToken")
        expect(input_field).to_have_attribute("type", "password")
        token = input_field.input_value()
        assert token and token not in page.content()
        temp = input_field.element_handle()
        reader = Client(host, bearer=token)
        receipt = reader.get("/runs/" + r["id"])
        assert receipt["counts"]["used"] == 5 and "rows" not in receipt
        reader.get("/storage", expected=403)
        reader.get("/versions/" + version["id"], expected=403)
        press("Reveal token")
        expect(input_field).to_have_attribute("type", "text")
        press("Done")
        expect(page.locator("#removeClient0")).to_be_visible()
        assert temp.evaluate("el=>el.value") == ""
        assert token not in page.content() and all(token not in s for s in urls)
        assert page.evaluate("!localStorage.length&&!sessionStorage.length")
        press("Revoke grant")
        expect(page.locator("#clients")).to_contain_text("No active grants")
        reader.get("/runs/" + r["id"], expected=401)
        cm = dict(schema, columns=[schema["columns"][0], dict(schema["columns"][1], unit="cm")])
        later = c.fit(c.upload(ds, raw, cm, version["id"]), recipe)
        press("Library")
        page.get_by_text("Filter local studies", exact=True).click()
        page.locator("#format").select_option("json")
        press("Apply filters")
        expect(page.locator("#catalogue")).to_contain_text("No matching")
        page.locator("#format").select_option("csv@1.0.0")
        page.locator("#compatible").select_option("ols1@1.0.0")
        press("Apply filters")
        press("Motion")
        press("Inspect " + later["id"][:8])
        press("Compare runs")
        page.locator("#reference").select_option(r["id"])
        press("Compare with current")
        expect(page.locator("#difference")).to_contain_text("Measurement units changed")
        expect(page.locator("#difference")).not_to_contain_text("Slope changed")
        page.get_by_text("Inspect diagnostic rows", exact=True).click()
        page.locator("#position").fill("3")
        press("Show rows")
        expect(page.locator("#diagnosticRows")).to_contain_text("Showing 3 diagnostic rows")
        page.set_viewport_size({"width": 320, "height": 750})
        fit()
        press("Study history")
        expect(page.locator("#history")).to_contain_text("ols1@1.0.0")
        fit()
        press("Review withdrawal or deletion")
        press("Delete permanently")
        expect(page.get_by_role("alert")).to_contain_text("exact deletion")
        c.upload(ds, raw, schema)
        page.locator("#typedConfirmation").fill("delete dataset and dependent records")
        press("Delete permanently")
        expect(page.get_by_role("alert")).to_contain_text("STALE_PREVIEW")
        assert c.get("/versions/" + version["id"])["id"] == version["id"]
        press("Keep dataset")
        press("Review withdrawal or deletion")
        page.locator("#typedConfirmation").fill("delete dataset and dependent records")
        press("Delete permanently")
        press("Withdrawal test")
        c.get("/runs/" + r["id"], expected=404)
        press("Review withdrawal or deletion")
        page.locator("#consentWithdrawal").check()
        press("Withdraw")
        expect(page.locator("#catalogue")).to_contain_text("No saved datasets")
        assert not errors
        assert not any("/api/v1/providers/" in s for s in urls)
        page.close()
        print(
            "Owner storage, dry cleanup, temporary grant, revocation, stale delete and withdrawal passed"
        )


if __name__ == "__main__":
    with TemporaryDirectory(prefix="lite-compute-dev-controls-") as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            run(browser, Path(tmp) / "library")
        finally:
            browser.close()
