"""Navigate one guest record, transfer and a paged synthetic search offline."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
import time
from pathlib import Path
from uuid import uuid4

from client import Client, service, sha
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow


def run(browser, data):
    with service(data, extra=["--simulate-providers"]) as (host, code, _):
        c = Client(host, code)
        seen, errors = [], []
        page = local(browser, c, errors, seen)
        alert = page.get_by_role("alert")
        contact = uuid4().hex + "@example.invalid"
        calls = []
        page.on("request", lambda r: calls.append(r.url))
        page.on("console", lambda s: calls.append(s.text))

        def at(name):
            return page.locator("#" + name)

        def press(name):
            item = at(name)
            expect(item).to_be_visible()
            expect(item).to_be_enabled()
            item.focus()
            page.keyboard.press("Enter")

        def usage():
            return c.get("/settings/providers")["usage"]

        press("settings")
        press("connect")
        at("recordNumber").fill("wrong")
        press("lookup")
        expect(alert).to_contain_text("ROUTE")
        at("recordNumber").fill("1")
        press("lookup")
        expect(at("send")).to_be_visible()
        press("discardPreview")
        expect(at("send")).to_have_count(0)
        press("lookup")
        expect(at("confirmRemote")).to_contain_text("/api/records/1")
        assert usage()["metadata"] == 0
        narrow(page)
        press("send")
        expect(at("hits")).to_contain_text("Selected version")
        assert ("GET", "/api/v1/providers/zenodo/records/1") in seen
        assert usage()["metadata"] == 1
        press("hit-0-0")
        expect(at("edition")).to_have_value("10.0000/example.1")
        for name in ("source", "license", "persistentId", "edition"):
            assert at(name).evaluate("x=>x.readOnly")
        at("agree").check()
        press("acquire")
        expect(alert).to_contain_text("Complete the source")
        at("creator").fill("Synthetic contributors")
        at("basis").fill("Synthetic fixture")
        for name in ("process", "retain"):
            at(name).check()
        expect(at("agree")).not_to_be_checked()
        expect(at("confirm")).not_to_be_checked()
        at("confirm").check()
        press("acquire")
        expect(alert).to_contain_text("Review the rights for this file")
        assert not c.get("/datasets")["items"]
        assert usage()["metadata"] == 1 and usage()["transfers"] == 0
        at("agree").press("Space")
        press("acquire")
        expect(at("confirmRemote")).to_contain_text("/api/records/1/files/example.csv/content")
        assert usage()["transfers"] == 0
        assert len(c.get("/datasets")["items"]) == 1
        press("discardPreview")
        press("acquire")
        expect(at("send")).to_be_visible()
        assert len(c.get("/datasets")["items"]) == 1
        time.sleep(1.3)
        press("send")
        expect(at("columnChoices")).to_contain_text("reading")
        at("col0-type").select_option("id")
        at("col1-type").select_option("int64")
        at("col1-unit").fill("1")
        at("acceptSchema").check()
        press("fullCheck")
        press("freeze")
        expect(at("freeze")).to_have_count(0)
        saved = c.get("/datasets")["items"][0]
        v = c.get("/datasets/" + saved["id"] + "/versions")["items"][0]
        assert v["raw"]["sha256"] == sha(b"key,reading\n001,8\n002,9\n")
        assert v["table"]["sample"][0] == ["001", "8"]
        assert not saved["rights"]["originals"] and not saved["rights"]["metadata"]
        assert usage()["metadata"] == 2 and usage()["transfers"] == 1
        press("settings")
        budget = at("budgetFigures")
        expect(budget).to_contain_text("24 hours after the response")
        totals = budget.get_by_role("region", name="Rolling allowances", exact=True)
        expect(totals.get_by_role("rowheader", name="File bytes", exact=True)).to_be_visible()
        by_name = totals.locator("tbody").evaluate("""body=>Object.fromEntries(
            Array.from(body.rows,r=>[r.cells[0].textContent,Array.from(r.cells,c=>c.textContent)]))""")
        status = usage()
        assert by_name["File attempts"][1:5] == ["1", "0", "2", "1"]
        assert by_name["File bytes"][1:5] == ["24", "0", str(128 << 20), str((128 << 20) - 24)]
        for name, release in (("File attempts", "transferReleaseMs"), ("File bytes", "byteReleaseMs")):
            assert page.evaluate("s=>Date.parse(s)", by_name[name][5]) == status[release]
        assert status["byteReleaseMs"] >= status["transferReleaseMs"] > 0
        for title in ("Rate windows", "How limits are applied"):
            budget.get_by_text(title, exact=True).press("Enter")
        assert budget.locator(".scroll").evaluate_all("""tables => tables.length === 4 &&
            tables.every(t=>t.clientWidth>0&&t.scrollWidth<=t.clientWidth+1)""")
        narrow(page)
        assert usage() == status
        page.get_by_text("Optional public contact", exact=True).click()
        at("term").fill("synthetic")
        at("contact").fill(contact)
        press("find")
        expect(alert).to_contain_text("Enter and approve")
        expect(at("contact")).to_have_value("")
        at("contact").fill(contact)
        at("identify").check()
        press("find")
        expect(at("confirmRemote")).to_contain_text("public contact you approved")
        expect(at("contact")).to_have_value("")
        assert contact not in page.content()
        at("term").fill("revised")
        expect(at("send")).to_have_count(0)
        assert usage()["metadata"] == 2
        at("contact").fill(contact)
        at("identify").check()
        press("find")
        expect(at("send")).to_be_visible()
        time.sleep(1.3)
        press("send")
        expect(at("next")).to_be_visible()
        press("next")
        expect(at("confirmRemote")).not_to_contain_text("public contact you approved")
        expect(at("confirmRemote")).to_contain_text("3 attempts for this search")
        assert usage()["metadata"] == 3
        time.sleep(2.55)
        press("send")
        expect(at("hits")).to_contain_text("Page 2")
        press("lookup0")
        expect(at("confirmRemote")).to_contain_text("2 attempts for this search")
        time.sleep(1.3)
        press("send")
        expect(at("hits")).to_contain_text("Selected version")
        assert usage()["metadata"] == 5
        press("refreshBudget")
        expect(at("budgetCheck")).to_contain_text("35 metadata")
        page.get_by_text("Change preferences", exact=True).click()
        at("pref-metadataAttempts24h").fill("60")
        press("apply")
        expect(at("limitStatus")).to_have_text("Limits saved. Previous usage still counts.")
        assert c.get("/settings/providers")["requested"]["metadataAttempts24h"] == 60
        expect(at("providers")).to_contain_text("35 of 40")
        page.get_by_text("Change preferences", exact=True).click()
        press("reset")
        press("resetYes")
        expect(at("connect")).to_be_visible()
        assert usage()["metadata"] == 5
        narrow(page)
        assert not errors and contact not in page.content()
        assert all(contact.split("@")[0] not in s for s in calls)
        page.context.close()
    for path in data.rglob("*"):
        if path.is_file():
            assert contact.encode() not in path.read_bytes()
    print(
        "Keyboard lookup, transfer consent, immutable draft, single-page contact and persistent usage passed"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-record-") as temp, sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-background-networking", "--disable-component-update"],
        )
        try:
            run(browser, Path(temp) / "library")
        finally:
            browser.close()
