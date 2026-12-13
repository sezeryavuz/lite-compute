# SPDX-License-Identifier: Apache-2.0
"""Declare a family and read the adjusted estimates without editing the recipe."""

import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from domain import close, references
from families import ids, marginal, table, values
from playwright.sync_api import expect, sync_playwright


def exercise(chrome, root):
    with service(root) as (host, code, _):
        table(Client(host, code))
    with service(root, False) as (host, code, _):
        page = chrome.new_page(viewport={"width": 320, "height": 780})
        page.set_default_timeout(12000)
        jobs, errors = [], []

        def local(route):
            req = route.request
            if urlsplit(req.url).netloc != host:
                errors.append("Unexpected origin")
                return route.abort()
            if req.method == "POST" and req.url.endswith("/jobs"):
                jobs.append(req.post_data_json)
            return route.continue_()

        page.route("**/*", local)
        page.on("pageerror", lambda e: errors.append(e.name))
        page.goto("http://" + host + "/")
        page.get_by_label("Owner code").fill(code)
        page.keyboard.press("Enter")

        def el(key):
            return page.locator("#" + key)

        def press(key):
            expect(el(key)).to_be_enabled()
            el(key).press("Enter")

        press("dataset0")
        press("v0")
        el("methodSearch").fill("Holm")
        expect(el("method")).to_have_value("holm@1.0.0")
        expect(el("inputKind")).to_have_value("")
        el("inputKind").select_option("simultaneous")
        expect(el("choices")).to_contain_text("These inputs are ineligible")
        el("inputKind").select_option("ordinary")
        el("pvalue").select_option("p")
        el("family").fill("Six hypotheses")
        el("hypotheses").fill("\n".join(ids))
        el("marginal").press("Space")
        expect(el("lower").locator('option[value="p"]')).to_have_count(0)
        el("lower").select_option("low")
        el("upper").select_option("high")
        el("binary64").check()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        press("preview")
        expect(page.locator("main")).to_contain_text("Marginal 95% limits")
        press("run")
        expect(page.locator("#export, #alert:visible")).to_be_visible(timeout=30000)
        assert not el("alert").is_visible(), el("alert").inner_text()
        assert len(jobs) == 1 and jobs[0]["marginal"] == marginal
        assert jobs[0]["inputKind"] == "ordinary" and jobs[0]["hypotheses"] == ids
        t = page.get_by_role("table").filter(has_text="Supplied marginal 95% interval · m")
        expect(t.locator("tbody tr")).to_have_count(6)
        for i, row in enumerate(t.locator("tbody tr").all()):
            label, raw, adjusted, bounds = row.locator("td").all_text_contents()
            assert label == ids[i] and bounds == f"{i - 3} to {i + 1}"
            close([float(raw), float(adjusted)], [float(values[i]), references["mixedHolm"][i]])
        expect(page.locator("main")).to_contain_text("Each supplied interval belongs")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        press("again")
        expect(el("lower")).to_have_value("low")
        el("marginal").press("Space")
        expect(el("lower")).to_have_count(0)
        assert '"marginal"' not in el("recipe").input_value()
        assert not errors
        page.close()
    print("Six raw and adjusted probabilities with individually labelled 95% intervals passed at 320 px")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-family-") as tmp, sync_playwright() as pw:
        chrome = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            exercise(chrome, Path(tmp) / "library")
        finally:
            chrome.close()
