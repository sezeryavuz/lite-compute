"""Keyboard review of floating-point levels, including the saved-run notice."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path

from client import Client, service
from numeric_levels import counts, zeroes
from playwright.sync_api import expect, sync_playwright
from unit_labels_browser import fit, open_page


def visit(browser, host, code, width, *, archived=False):
    page, errors = open_page(browser, host, code, width, "Signed zeros")
    el = lambda name: page.locator("#" + name)
    main = page.locator("main")
    if archived:
        expect(el("history").get_by_text("Review numeric levels")).to_have_count(2)
        expect(el("history")).not_to_contain_text("exact match")
        el("run0").press("Enter")
        expect(main).to_contain_text("could count negative and positive zero separately")
        expect(main).not_to_contain_text("Recorded replay · exact match")
        expect(el("export")).to_have_count(0)
        expect(el("verify")).to_have_count(0)
        expect(el("again")).to_have_text("Review levels")
        fit(page)
        el("again").press("Enter")
    else:
        el("v0").press("Enter")
        el("method").select_option(counts["method"])
        el("response").select_option("x")
    expect(el("numericLevels")).to_contain_text("share one level, 0.0")
    fit(page)
    if not archived:
        el("preview").press("Enter")
        expect(el("population")).to_contain_text("4present4selected4used")
        el("run").press("Enter")
        expect(el("verify")).to_be_visible(timeout=30000)
        table = page.locator("table").filter(has_text="Total fraction")
        expect(table.locator("tbody tr")).to_have_count(1)
        expect(table.locator("tbody tr > *").nth(1)).to_have_text("0.0")
        expect(table.locator("tbody tr > *").nth(2)).to_have_text("4")
        fit(page)
        el("verify").press("Enter")
        el("localReplay").press("Enter")
        expect(main).to_contain_text("Fresh replay · exact match", timeout=30000)
        fit(page)
    assert not errors
    page.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-levels-") as tmp:
        root = Path(tmp) / "lab"
        with service(root) as (host, code, _):
            zeroes(Client(host, code))
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
            try:
                for width in (320, 1180):
                    with service(root, False) as (host, code, _):
                        visit(browser, host, code, width)
                    print(width, "numeric level, four observations and fresh keyboard replay checked")
            finally:
                browser.close()
