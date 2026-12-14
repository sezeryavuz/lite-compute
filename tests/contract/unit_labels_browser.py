"""Inspect and preserve source labels by keyboard through two conversions."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from playwright.sync_api import expect, sync_playwright
from unit_labels import check, keep, source


def open_page(browser, host, code, width, title="Paired lengths"):
    page = browser.new_page(
        viewport={"width": width, "height": 740}, color_scheme="dark" if width == 320 else "light"
    )
    errors = []

    def route(r):
        if urlsplit(r.request.url).netloc != host:
            errors.append("external request")
            return r.abort()
        return r.continue_()

    page.route("**/*", route)
    page.on("pageerror", lambda exc: errors.append(exc.name))
    page.goto("http://" + host + "/")
    page.get_by_label("Owner code").fill(code)
    page.keyboard.press("Enter")
    page.get_by_role("button", name=title, exact=True).press("Enter")
    expect(page.locator("#v0")).to_be_visible()
    return page, errors


def fit(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")


def convert(page, host):
    el = lambda name: page.locator("#" + name)
    el("transform").press("Enter")
    for i, step in enumerate(keep):
        el("newOp").select_option("convert")
        el("stepcolumn").select_option(step["column"])
        el("stepunitColumn").select_option("symbol")
        el("stepto").select_option("m")
        el("stepScale").fill("3")
        if not i:
            expect(el("operation")).to_contain_text("Keeping the source labels")
            expect(el("keepUnitLabels")).to_have_count(0)
        else:
            toggle = el("keepUnitLabels")
            expect(toggle).to_be_checked()
            toggle.press("Space")
            expect(el("operation")).to_contain_text("zero or missing")
            el("reviewSteps").press("Enter")
            expect(el("changes")).to_contain_text("symbol now lists the target unit")
            toggle.press("Space")
            expect(el("derive")).to_have_count(0)
        fit(page)
        el("reviewSteps").press("Enter")
        expect(el("derive")).to_be_visible()
        expect(el("changes")).to_contain_text("symbol keeps the input units")
        expect(el("changes")).to_contain_text(step["column"] + " in m")
        fit(page)
        if i == 0:
            el("extend").press("Enter")
    expect(el("changes")).to_contain_text("4.200")
    with page.expect_response(
        lambda r: r.url.endswith("/transforms") and urlsplit(r.url).netloc == host
    ) as result:
        el("derive").press("Enter")
    assert result.value.status == 201
    w = result.value.json()
    assert w["transform"]["steps"] == keep
    expect(el("population")).to_contain_text("Source labels retained at step 1 (symbol), step 2 (symbol)")
    expect(el("population")).to_contain_text("4.200")
    expect(el("population")).to_contain_text("mm")
    el("inspectRecords").locator("summary").first.press("Enter")
    expect(el("observationWindow")).to_contain_text("Source labels retained")
    expect(el("observationWindow")).to_contain_text("near (m)")
    fit(page)
    return w


def journey(browser, folder, width):
    with service(folder) as (host, code, _):
        c = Client(host, code)
        source(c)
    with service(folder, False) as (host, code, _):
        page, errors = open_page(browser, host, code, width)
        page.locator("#v0").press("Enter")
        w = convert(page, host)
        assert not errors, errors
        page.close()
    with service(folder, False) as (host, code, _):
        c = Client(host, code)
        check(c, c.get("/versions/" + w["id"]))
    print("Input labels, review invalidation and two keyboard conversions passed at", width)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-labels-") as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            for width in (320, 1180):
                journey(browser, Path(tmp) / str(width), width)
        finally:
            browser.close()
