"""A one-choice comparison preserves reviewed data and requires fresh confirmation."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from comparisons import welch
from domain import method_id
from playwright.sync_api import expect, sync_playwright
from regression_scale import spec, upload
from replay_browser import enter, local, narrow
from transform import assay, assay_schema, clean


def review(page, jobs, dataset, run, next_recipe):
    enter(page, "Library")
    enter(page, dataset)
    action = "Inspect " + run["id"][:8]
    expect(page.locator("#run0")).to_be_visible()
    if not page.get_by_role("button", name=action, exact=True).count():
        page.locator("#runsNext").press("Enter")
    enter(page, action)
    enter(page, "Change choices")
    method = page.locator("#method")
    expect(method).to_have_value(run["recipe"]["method"])
    paired_label = {
        "linear": "Multiple linear regression",
        "hc3": "Linear regression with HC3",
        "student": "Pooled Student t",
        "welch": "Welch difference of means",
        "anova": "Classical one-way ANOVA",
        "welch_anova": "Welch one-way ANOVA",
    }
    alternate = paired_label[next_recipe["method"].split("@")[0]]
    # Switching never applies a manual edit or sends it to the worker.
    page.locator("#advanced summary").click()
    page.locator("#recipe").fill(json.dumps(dict(next_recipe, family="Unconfirmed text")))
    expect(page.locator("#switchVariance")).to_be_hidden()
    enter(page, "Return to form")
    enter(page, "Review " + alternate)
    expect(method).to_be_focused()
    expect(method).to_have_value(next_recipe["method"])
    expect(page.locator("#assumptions")).to_contain_text("same measurements")
    draft = json.loads(page.locator("#recipe").input_value())
    expected = dict(next_recipe, design=dict(next_recipe["design"], independent=False), floatReview=False)
    checks = ["independent", "binary64"]
    if "commonVariance" in expected:
        expected["commonVariance"] = False
        checks.append("commonVariance")
    assert draft == expected
    for name in [*checks, "designReview"]:
        expect(page.locator("#" + name)).not_to_be_checked()
    enter(page, "Preview selection")
    expect(page.locator("#alert")).to_contain_text("Confirm the study design first")
    assert not jobs
    # Editing this draft must not change either the other draft or its declared contrast.
    page.locator("#testFamily").fill("Another family")
    method.select_option(run["recipe"]["method"])
    assert json.loads(page.locator("#recipe").input_value()) == run["recipe"]
    enter(page, "Return to " + alternate)
    expect(page.locator("#testFamily")).to_have_value("Another family")
    page.locator("#testFamily").fill(next_recipe["family"])
    for name in [*checks, "designReview"]:
        page.locator("#" + name).check()
    assert json.loads(page.locator("#recipe").input_value()) == next_recipe
    enter(page, "Preview selection")
    expect(page.locator("#run")).to_be_enabled(timeout=20000)
    assert not jobs
    enter(page, "Run analysis")
    comparison = page.locator("#comparison")
    expect(comparison).to_contain_text("Uncertainty on the same observations", timeout=30000)
    assert jobs == [next_recipe]
    jobs.clear()
    narrow(page)


def exercise(browser, root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        v = upload(c, 0, 0, "noise")
        classical, robust = [
            dict(spec(k), missing="stop", family="Fixed slopes", exploratory=True)
            for k in ("linear", "hc3")
        ]
        source = c.upload(c.dataset("Group differences"), assay, assay_schema())
        w = c.transform(source, clean)
        unequal = dict(welch, family="Group contrasts")
        pooled = dict(unequal, method=method_id("student"), commonVariance=True)
        initial = c.fit(v, classical)
        second = c.fit(w, unequal)
        errors, seen, jobs = [], [], []
        page = local(browser, c, errors, seen)

        def requested(req):
            if req.method == "POST" and urlsplit(req.url).path.endswith("/jobs"):
                jobs.append(req.post_data_json)

        page.on("request", requested)
        review(page, jobs, "Unit change", initial, robust)
        review(page, jobs, "Group differences", second, pooled)
        page.set_viewport_size(dict(width=1180, height=890))
        page.emulate_media(color_scheme="light")
        review(page, jobs, "Group differences", c.fit(w, pooled), unequal)
        review(page, jobs, "Unit change", c.fit(v, robust), classical)
        assert not errors and not jobs
        page.close()
        print("Four variance switches, distinct drafts, fresh design review and four confirmed runs")


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-method-switch-") as d,
        sync_playwright() as driver,
    ):
        browser = driver.chromium.launch(
            channel="chrome", args=["--disable-background-networking", "--disable-component-update"]
        )
        try:
            exercise(browser, Path(d) / "library")
        finally:
            browser.close()
