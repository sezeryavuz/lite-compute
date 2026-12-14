"""Exercise review and correction of a selection limit by keyboard."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path

from client import Client, service
from playwright.sync_api import expect, sync_playwright
from selection_bounds import boundary, measure, reviewed
from unit_labels_browser import fit, open_page


def visit(browser, host, code, width, archived=False):
    page, errors = open_page(browser, host, code, width, "Thresholds")
    el = lambda key: page.locator("#" + key)
    jobs = []

    def observe(r):
        if r.method == "POST" and r.url.endswith("/jobs"):
            jobs.append(r.post_data_json)

    page.on("request", observe)
    if archived:
        expect(el("history").get_by_text("Review filter precision")).to_have_count(2)
        expect(el("history")).not_to_contain_text("exact match")
        el("run0").press("Enter")
        expect(page.locator("main")).to_contain_text("An earlier calculation used a rounded threshold")
        expect(page.locator("main")).not_to_contain_text("Recorded replay · exact match")
        expect(el("export")).to_have_count(0)
        expect(el("verify")).to_have_count(0)
        expect(el("again")).to_have_text("Review filter")
        fit(page)
        el("again").press("Enter")
        expect(el("filter0Value")).to_have_value(boundary)
    else:
        el("v0").press("Enter")
        el("method").select_option("norm@1.0.0")
        el("x").select_option("y")
        el("binary64").check()
        el("addFilter").press("Enter")
        el("filter0Key").select_option("x")
        el("filter0Op").select_option("lt")
        el("filter0Value").fill(boundary)
    limits = el("filterLimits")
    expect(limits).to_contain_text("Review filter precision.")
    expect(limits).to_contain_text(boundary)
    expect(limits).to_contain_text("9007199254740992")
    fit(page)
    el("preview").press("Enter")
    expect(el("alert")).to_contain_text("FILTER_PRECISION")
    assert not jobs
    expect(el("run")).to_have_count(0)
    el("filter0Value").fill("+900719925474099400e-2")
    expect(limits).to_be_empty()
    el("filter0Value").fill("0.10000000000000001")
    expect(limits).to_contain_text("Binary64 limit")
    el("filter0Value").fill(reviewed)
    expect(limits).to_be_empty()
    if archived:
        # Keep the correction separate from the historical run.
        assert not errors and not jobs
        page.close()
        return
    el("preview").press("Enter")
    expect(el("population")).to_contain_text("3present2selected2used")
    el("run").press("Enter")
    expect(el("verify")).to_be_visible(timeout=30000)
    assert len(jobs) == 1 and jobs[0]["where"][0]["value"] == reviewed
    assert not errors
    fit(page)
    page.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-threshold-") as tmp:
        root = Path(tmp) / "library"
        with service(root) as (host, code, _):
            measure(Client(host, code))
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
            try:
                for width in (320, 1180):
                    with service(root, False) as (host, code, _):
                        visit(browser, host, code, width)
                    print(width, "threshold review, refusal and deliberate correction passed")
            finally:
                browser.close()
