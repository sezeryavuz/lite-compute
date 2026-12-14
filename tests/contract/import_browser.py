"""File selection, permissions, reviewed types and linked corrections without JSON edits."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import service
from parquet_files import fixture
from playwright.sync_api import expect, sync_playwright


def journey(browser, folder):
    with service(folder / "library") as (host, code, _):
        page = browser.new_page(viewport={"width": 320, "height": 800})
        page.set_default_timeout(12000)
        errors = []
        requests = []

        def local(route):
            req = route.request
            if urlsplit(req.url).netloc != host:
                errors.append("unexpected origin")
                return route.abort()
            requests.append(req.url)
            if req.method == "POST" and req.url.endswith("/drafts"):
                assert "content-disposition" not in req.headers
                assert req.headers["content-type"] == "application/octet-stream"
            route.continue_()

        page.route("**/*", local)
        page.on("pageerror", lambda err: errors.append(err.name))
        page.goto("http://" + host + "/")
        page.get_by_label("Owner code").fill(code)
        page.keyboard.press("Enter")

        def press(name):
            node = page.get_by_role("button", name=name, exact=True)
            expect(node).to_be_enabled()
            node.focus()
            page.keyboard.press("Enter")

        def fit():
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")

        def fill(name, text):
            page.locator("#" + name).fill(text)

        def select(name, choice):
            page.locator("#" + name).select_option(choice)

        def check(name):
            page.locator("#" + name).check()

        def rights(title):
            fill("title", title)
            fill("creator", "Synthetic author")
            fill("citation", "Synthetic fixture")
            fill("edition", "1")
            fill("license", "CC0-1.0")
            fill("basis", "Synthetic permission")
            check("process")
            check("retain")

        def choose(data, exact):
            page.locator("#file").set_input_files(
                dict(name="synthetic-dont-send.csv", mimeType="text/csv", buffer=data)
            )
            if exact:
                select("reader", "csv@1.0.0")

        def accept():
            check("acceptSchema")
            press("Validate all rows")

        def line():
            expect(page.locator("#method")).to_have_value("summary@1.0.0")
            select("method", "ols1@1.0.0")
            expect(page.locator("#preview")).to_be_enabled()
            assert "where" not in json.loads(page.locator("#recipe").input_value())
            press("Preview selection")
            press("Run analysis")

        data = b"time,distance\n0,0\n1,2\n2,4\n3,6\n4,8\n"
        press("Import a table")
        expect(page.locator("#availableSpace")).to_contain_text("128 columns per table in this library")
        choose(data, True)
        rights("Motion")
        fit()
        press("Create and inspect draft")
        expect(page.get_by_role("alert")).to_contain_text("rights")
        assert not any(url.endswith("/drafts") for url in requests)
        check("confirm")
        press("Create and inspect draft")
        expect(page.locator("#col0-unit")).to_be_visible()
        fit()
        accept()
        expect(page.get_by_role("alert")).to_contain_text("Supply the unit")
        fill("col0-unit", "s")
        fill("col1-unit", "m")
        accept()
        press("Edit interpretation")
        expect(page.locator("#col1-unit")).to_have_value("m")
        accept()
        fill("note", "Five synthetic pairs")
        press("Freeze version")
        line()
        expect(page.get_by_role("heading", name="2 m/s", exact=True)).to_be_visible()
        expect(page.locator("#correct")).to_have_count(0)
        press("Export")
        expect(page.locator("main")).to_contain_text("No sharing permission")
        expect(page.locator("#examine")).to_have_count(0)
        press("Back to run")
        press("Replay here")
        expect(page.locator("main")).to_contain_text("No export")
        press("Confirm local replay")
        expect(page.get_by_text("Fresh replay · exact match")).to_be_visible()
        assert not any("/exports" in url for url in requests)
        press("Study history")
        press("New version")
        choose(data.replace(b"4,8", b"4,9"), True)
        check("confirm")
        press("Create and inspect draft")
        expect(page.locator("#col0-unit")).to_have_value("s")
        accept()
        expect(page.locator("#note")).to_be_visible()
        press("Library")
        press("Motion")
        expect(page.locator("#drafts")).to_contain_text("corrects")
        expect(page.locator("#drafts")).to_contain_text("succeeded")
        fit()
        page.locator("#draft0").press("Enter")
        expect(page.locator("#note")).to_have_value("Reviewed replacement")
        press("Edit interpretation")
        expect(page.locator("#col1-unit")).to_have_value("m")
        accept()
        fill("note", "Rechecked instrument")
        press("Freeze version")
        line()
        expect(page.get_by_role("heading", name="2.2 m/s", exact=True)).to_be_visible()
        expect(page.get_by_text("Record 5 · distance (m) changed from 8 to 9.")).to_be_visible()
        fit()
        press("Library")
        press("Import a table")
        choose(b"sample,reading,note\n001,1.5,<em>literal</em>\n002,NA,=TEST()\n003,3.0,ok\n", False)
        rights("Assay")
        check("confirm")
        press("Create and inspect draft")
        expect(page.locator("#col0-type")).to_have_value("id")
        expect(page.locator("#col1-type")).to_have_value("decimal")
        expect(page.locator("main em")).to_have_count(0)
        expect(page.locator("main")).to_contain_text("<em>literal</em>")
        fill("col1-unit", "mg/L")
        accept()
        expect(page.get_by_role("alert")).to_contain_text("INVALID_DECIMAL")
        fill("col1-tokens", "NA")
        select("col1-reason0", "failed_measurement")
        accept()
        expect(page.locator("main")).to_contain_text("Failed measurement")
        press("Edit interpretation")
        expect(page.locator("#col1-reason0")).to_have_value("failed_measurement")
        accept()
        expect(
            page.get_by_role("cell", name="1 missing token · Failed measurement", exact=True)
        ).to_be_visible()
        press("Freeze version")
        expect(page.locator("#method")).to_have_value("profile@1.0.1")
        expect(page.locator("#population")).to_contain_text("001")
        page.get_by_text("Explore records and sources", exact=True).click()
        expect(page.locator("#observationWindow")).to_contain_text("failed measurement")
        fit()
        press("Library")
        press("Import a table")
        page.locator("#file").set_input_files(
            dict(
                name="synthetic-dont-send.parquet",
                mimeType="application/octet-stream",
                buffer=fixture(v2=True, compressed=True),
            )
        )
        expect(page.locator("#reader")).to_have_value("parquet")
        rights("Signed integers")
        check("confirm")
        press("Create and inspect draft")
        expect(page.locator("#columnChoices")).to_contain_text("INT32 · Signed 32-bit integer · required")
        expect(page.locator("main")).to_contain_text("1 page checksum verified")
        fit()
        fill("col0-unit", "s")
        accept()
        expect(page.locator("main")).to_contain_text("in expanded values")
        fit()
        press("Freeze version")
        expect(page.locator("#population")).to_contain_text("-2")
        press("Library")
        press("Import a table")
        choose(b"x\n" + b"1234567\n" * 290000, False)
        rights("Long review")
        check("confirm")
        press("Create and inspect draft")
        press("Leave draft")
        expect(page.locator("#drafts")).to_contain_text("uploaded")
        page.locator("#draft0").press("Enter")
        press("Inspect this source")
        select("col0-type", "int64")
        fill("col0-unit", "1")
        accept()
        expect(page.locator("#cancelValidation")).to_be_enabled()
        fit()
        press("Cancel validation")
        expect(page.get_by_role("alert")).to_contain_text("Validation cancelled")
        press("Leave draft")
        expect(page.locator("#drafts")).to_contain_text("cancelled")
        page.locator("#draft0").press("Enter")
        expect(page.locator("main")).to_contain_text("last review was cancelled")
        press("Inspect this source")
        expect(page.locator("#col0-unit")).to_have_value("1")
        assert not errors
        assert not any("synthetic-dont-send" in url or "/api/v1/providers/" in url for url in requests)
        page.close()
        print(
            "Browser import, permission stop, type review, nulls, linked correction, resume and cancellation passed"
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-files-") as tmp, sync_playwright() as pw:
        chrome = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            journey(chrome, Path(tmp))
        finally:
            chrome.close()
