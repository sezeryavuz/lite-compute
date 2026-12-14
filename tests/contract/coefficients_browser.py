"""Inspect small regression intervals in their own units from a saved fit."""

# SPDX-License-Identifier: Apache-2.0
import math
import tempfile
from pathlib import Path

from client import Client, service
from playwright.sync_api import expect, sync_playwright
from regression_scale import compare_fit, read, spec, upload
from replay_browser import enter, local, narrow


def inspect(page, run, seen):
    enter(page, "Inspect " + run["id"][:8])
    expect(page.get_by_role("heading", name="Coefficients", exact=True)).to_be_visible()
    assert page.get_by_role("img", name="Coefficient estimates in m", exact=True).count() == 1
    assert page.get_by_role("img", name="Coefficient estimates in m/s", exact=True).count() == 1
    box = page.locator("#coefficientFocus")
    box.locator("summary").press("Enter")
    choice = box.get_by_role("combobox", name="Coefficient to inspect")
    expect(choice).to_have_value("0")
    rows = run["result"]["estimates"]["coefficients"]
    display = box.get_by_role("status")
    previous = len(seen)
    # Native select typeahead works with both Apple and Linux keyboards.
    # Tab clears the typeahead buffer between the two numbered shortcuts.
    for index, key in [(1, "2"), (0, "1")]:
        if index == 0:
            choice.press("Tab")
        choice.press(key)
        expect(choice).to_be_focused()
        expect(choice).to_have_value(str(index))
        row = rows[index]
        expect(display).to_contain_text(row["term"] + " · " + row["unit"])
        expect(display).to_contain_text(run["result"]["estimates"]["intervalType"])
        if row["interval"] is None:
            expect(display).to_contain_text(row["reason"])
            assert display.locator("svg").count() == 0
        else:
            low, high = row["interval"]
            values = list(map(float, display.locator("dd").all_text_contents()))
            assert values == [low, row["estimate"], high, row["se"]]
            assert display.locator("svg").count() == 1
            expect(display).to_contain_text("above zero")
            dot = display.locator("circle").evaluate("e=>e.cx.baseVal.value")
            assert math.isclose(dot, 180, abs_tol=1e-8)
        narrow(page)
        assert box.evaluate("e=>e.scrollWidth<=e.clientWidth")
    assert len(seen) == previous


def long_label(page):
    # The plot can abbreviate names. The index must resolve to an unambiguous table row.
    full = "rate[<b>fast</b>]"
    output = page.evaluate(
        """name=>{
        const p={term:name}
        return [coefficientName(p,5,true), coefficientName(p,5), coefficientName({term:"Intercept"},0,true)]
    }""",
        full,
    )
    assert output == ["Term 6", "6. " + full, "Intercept"]


def boundary_examples(page):
    # Synthetic presentation inputs for cases in which a zoom is misleading.
    for lo, mid, hi, note in [
        (-1e308, 0, 1e308, "includes zero"),
        (-1, -0.5, 0, "includes zero"),
        (-4, -3, -2, "below zero"),
        (1, 1, math.nextafter(1.0, 2.0), "above zero"),
        (1, 1, 1, "same stored value"),
    ]:
        item = dict(term="<b>x</b>", unit="m/s", estimate=mid, se=0.1, interval=[lo, hi])
        page.evaluate(
            """p=>{
            const el = document.querySelector("#coefficientReadout")
            el.innerHTML=coefficientDetail(p, "Marginal 95% Student t")
        }""",
            item,
        )
        live = page.locator("#coefficientReadout")
        expect(live).to_contain_text(note)
        expect(live).to_contain_text("<b>x</b>")
        assert live.locator("b").count() == 0
        assert live.locator("svg").count() == int(hi != lo)
        if hi != lo:
            x = live.locator("svg circle").evaluate("e=>e.cx.baseVal.value")
            assert math.isfinite(x) and 0 < x < 360
            assert live.locator("svg [stroke-dasharray]").count() == int(lo <= 0 <= hi)
            values = list(map(float, live.locator("dd").all_text_contents()))
            assert values == [lo, mid, hi, 0.1]
        narrow(page)


def exercise(browser, root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        records = []
        data = upload(c, 400, 0, "noise")
        for kind in ("linear", "hc3"):
            run = c.fit(data, spec(kind))
            compare_fit(run["result"], kind, 400, 0, "noise", read())
            records.append(run)
        other = upload(c, 0, 0, "perfect")
        run = c.fit(other, spec("linear"))
        compare_fit(run["result"], "linear", 0, 0, "perfect", read())
        records.append(run)
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        for width, theme in [(320, "dark"), (1180, "light")]:
            page.set_viewport_size(dict(width=width, height=760))
            page.emulate_media(color_scheme=theme)
            for run in records:
                enter(page, "Library")
                # Identical titles. Choose by the displayed dataset ID.
                entry = page.locator("article.entry").filter(has_text=run["dataset"][:8])
                entry.get_by_role("button", name="Unit change", exact=True).press("Enter")
                inspect(page, run, seen)
            long_label(page)
            boundary_examples(page)
            print(width, "classical and HC3, perfect fit, five boundary cases, local keyboard control")
        assert not errors, errors


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-coefficients-") as d,
        sync_playwright() as p,
    ):
        browser = p.chromium.launch(
            channel="chrome", args=["--disable-background-networking", "--disable-component-update"]
        )
        try:
            exercise(browser, Path(d) / "library")
        finally:
            browser.close()
