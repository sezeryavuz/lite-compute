"""Check the pivot stop and review by keyboard at both layout widths."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path

from ancestry import rows
from client import Client, service
from matching import unknown, visits
from playwright.sync_api import expect, sync_playwright
from unit_labels_browser import fit, open_page


def form(page):
    el = lambda name: page.locator("#" + name)
    el("transform").press("Enter")
    el("newOp").select_option("wide")
    expect(el("operation")).to_contain_text("complete, exact keys")
    el("stepkeys0").press("Space")
    el("stepvariable").select_option("visit")
    el("stepvalue").select_option("reading")
    el("stepLevels").fill("pre\npost")
    fit(page)
    el("reviewSteps").press("Enter")


def stop(page):
    form(page)
    expect(page.locator("#alert")).to_contain_text("PIVOT_KEY")
    expect(page.locator("#alert")).to_contain_text("Records 1 · subject")
    expect(page.locator("#alert")).to_be_focused()
    expect(page.locator("#derive")).to_have_count(0)
    fit(page)


def journey(browser, folder, width):
    with service(folder) as (host, code, _):
        c = Client(host, code)
        v = visits(c)
        c.upload(v["dataset"], unknown.replace(b"\n,", b"\nS0,"), v["table"]["schema"])
    with service(folder, False) as (host, code, _):
        page, errors = open_page(browser, host, code, width, "Two visits")
        el = lambda name: page.locator("#" + name)
        el("v1").press("Enter")
        stop(page)
        el("home").press("Enter")
        el("dataset0").press("Enter")
        el("v0").press("Enter")
        form(page)
        expect(el("changes")).to_contain_text("Matching keys verified · subject")
        expect(el("derive")).to_be_focused()
        fit(page)
        el("stepkeys0").press("Space")
        expect(el("derive")).to_have_count(0)
        el("stepkeys0").press("Space")
        el("reviewSteps").press("Enter")
        expect(el("derive")).to_be_visible()
        with page.expect_response(lambda r: r.url.endswith("/transforms")) as result:
            el("derive").press("Enter")
        assert result.value.status == 201
        w = result.value.json()
        expect(el("population")).to_contain_text("S0")
        fit(page)
        assert not errors, errors
        page.close()
    with service(folder, False) as (host, code, _):
        c = Client(host, code)
        assert c.get("/versions/" + w["id"]) == w
        assert [r["left"] for r in rows(c, w)["items"]] == [[1, 2], [3, 4]]
    print("Pivot stop, key review, invalidation and restored membership passed at", width)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-keys-") as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            for width in (320, 1180):
                journey(browser, Path(tmp) / str(width), width)
        finally:
            browser.close()
