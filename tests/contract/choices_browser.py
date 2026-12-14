# SPDX-License-Identifier: Apache-2.0
"""Build a new analysis on a prepared table, with no sample recipe or JSON edits."""

import json
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from playwright.sync_api import expect, sync_playwright
from transform import assay, assay_schema, clean


def journey(browser, root):
    with service(root / "library") as (host, code, _):
        c = Client(host, code)
        original = c.upload(c.dataset("Specimens"), assay, assay_schema())
        c.transform(original, clean)
    with service(root / "library", fresh=False) as (host, code, _):
        page = browser.new_page(viewport={"width": 360, "height": 720})
        page.set_default_timeout(10000)
        errors, jobs = [], []

        def local(route):
            req = route.request
            if urlsplit(req.url).netloc != host:
                errors.append("unexpected origin")
                return route.abort()
            if req.method == "POST" and req.url.endswith("/jobs"):
                jobs.append(req.post_data_json)
            return route.continue_()

        page.route("**/*", local)
        page.on("pageerror", lambda err: errors.append(err.name))
        page.goto("http://" + host + "/")
        page.get_by_label("Owner code").fill(code)
        page.keyboard.press("Enter")

        def el(name):
            return page.locator("#" + name)

        def select(name, value):
            el(name).select_option(value)

        def press(name):
            expect(el(name)).to_be_enabled()
            el(name).focus()
            page.keyboard.press("Enter")

        def choices():
            return json.loads(el("recipe").input_value())

        press("dataset0")
        press("v0")
        expect(el("method")).to_have_value("profile@1.0.1")
        expect(el("missing").locator("option")).to_have_count(1)
        expect(el("missing")).to_contain_text("Include missing")
        el("methodSearch").fill("not-a-method")
        expect(el("preview")).to_be_hidden()
        el("methodSearch").fill("Tukey")
        expect(el("assumptions")).to_contain_text("unresolved")
        expect(el("preview")).to_be_hidden()
        el("methodSearch").fill("half credit")
        expect(el("method")).to_have_value("mann_whitney@1.0.1")
        summary = el("assumptions").get_by_text("Sampling, units and exclusions", exact=True)
        summary.press("Enter")
        expect(el("assumptions")).to_contain_text("half credit")
        expect(el("assumptions")).to_contain_text("One unique sampling")
        el("assumptions").get_by_text("Method version and inputs", exact=True).press("Enter")
        expect(el("assumptions")).to_contain_text("tests/contract/ordinal.py")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        el("methodSearch").fill("Welch difference")
        select("group", "arm")
        select("level0", "B")
        select("level1", "A")
        press("addFilter")
        select("filter0Key", "role")
        select("filter0Op", "eq")
        el("filter0Value").fill("specimen")
        select("unitKey", "sample")
        select("studyType", "assigned")
        select("designKind", "clustered")
        el("allocation").fill("specimen")
        el("independent").check()
        el("binary64").check()
        el("designReview").check()
        press("preview")
        expect(el("alert")).to_contain_text("DESIGN")
        assert not jobs
        select("designKind", "independent")
        expect(el("independent")).not_to_be_checked()
        el("testFamily").fill("Assay contrasts")
        el("designReview").check()
        el("allocation").fill("Independent specimen")
        expect(el("designReview")).not_to_be_checked()
        el("independent").check()
        el("designReview").check()
        press("preview")
        expect(el("alert")).to_contain_text("MISSING_REQUIRED")
        select("missing", "complete_cases")
        press("preview")
        expect(el("population")).to_contain_text("10present9selected7used")
        expect(el("execute")).not_to_contain_text("Exploratory")
        cost = page.locator(".cost", has_text="Worker memory limit")
        expect(cost).to_contain_text("704 MiB including a query buffer up to 192 MiB")
        expect(cost).to_contain_text("Scratch space limit · 512 MiB")
        press("editSelection")
        el("filter0Value").fill("control")
        expect(el("run")).to_have_count(0)
        expect(el("population").locator(".counts")).to_have_count(0)
        el("filter0Value").fill("specimen")
        press("preview")
        press("run")
        expect(page.get_by_role("heading", name="B minus A")).to_be_visible(timeout=20000)
        expect(page.locator(".big")).to_have_text("2 mg/L")
        assert jobs[0]["where"] == [dict(column="role", op="eq", value="specimen")]
        assert jobs[0]["design"]["unitKey"] == "sample"
        assert jobs[0]["design"]["studyType"] == "assigned"
        assert not jobs[0].get("exploratory") and jobs[0]["family"] == "Assay contrasts"
        # Make exactly one exploratory exclusion in the UI. The old group
        # definition and three-digit identifier must survive the round trip.
        press("again")
        press("addFilter")
        select("filter1Key", "sample")
        select("filter1Op", "ne")
        el("filter1Value").fill("008")
        el("exploratory").check()
        el("designReview").check()
        press("preview")
        expect(el("population")).to_contain_text("10present8selected6used")
        expect(el("execute")).to_contain_text("Exploratory")
        press("run")
        expect(el("comparison")).to_contain_text("sample different from 008", timeout=20000)
        expect(el("comparison")).to_contain_text("Estimate changed from 2 to 1.333333 mg/L")
        assert jobs[1]["where"] == [
            *jobs[0]["where"],
            dict(column="sample", op="ne", value="008"),
        ]
        expect(el("comparison")).to_contain_text("Exploratory")
        assert jobs[1] == dict(jobs[0], where=jobs[1]["where"], exploratory=True)
        press("again")
        press("filter1Remove")
        el("methodSearch").fill("Grouped moments")
        select("group", "arm")
        select("divisor", "0")
        select("missing", "available_cases")
        el("binary64").check()
        assert choices()["ddof"] == 0 and choices()["where"] == jobs[0]["where"]
        press("preview")
        press("run")
        expect(page.get_by_role("heading", name="Descriptive statistics")).to_be_visible(timeout=20000)
        assert jobs[2]["method"] == "moments@1.0.0"
        press("again")
        el("methodSearch").fill("")
        options = el("method").locator("option").all()
        assert len(options) >= 28
        for option in options:
            key = option.get_attribute("value")
            select("method", key)
            if el("preview").is_visible():
                assert key == choices()["method"]
                if key.startswith(("holm@", "bh@")):
                    assert "where" not in choices()
                    expect(el("addFilter")).to_have_count(0)
                    expect(el("missing").locator("option")).to_have_count(1)
                assert el("advanced").get_attribute("open") is None
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert not errors, errors
        page.close()
        print("Method search, blocked designs, missing-data stop and one Welch exclusion passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-choices-") as tmp, sync_playwright() as pw:
        chrome = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            journey(chrome, Path(tmp))
        finally:
            chrome.close()
