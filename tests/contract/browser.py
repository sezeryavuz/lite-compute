# SPDX-License-Identifier: Apache-2.0
"""Isolated Chromium acceptance. Only generated examples and a loopback service."""

import os
import tempfile
import time
from pathlib import Path
from urllib.parse import urlsplit

from client import service
from playwright.sync_api import expect, sync_playwright


def inspect_intervals(page):
    # The balanced design gives SE = 1/sqrt(119997) for all three terms.
    # These are the full-precision R limits, independently checked in Decimal.
    data = Path(__file__).resolve().parents[1] / "science" / "factorial_tails.tsv"
    vectors = [list(map(float, line.split())) for line in data.read_text().splitlines()]
    box = page.locator("#coefficientFocus")
    box.locator("summary").press("Enter")
    picker = box.get_by_role("combobox", name="Coefficient to inspect")
    for i in (0, 2, 1):
        picker.select_option(str(i))
        view = box.get_by_role("status")
        name = ("Intercept", "x", "z")[i]
        expect(view).to_contain_text(name + " · mV")
        expect(view).to_contain_text("below zero" if i == 2 else "above zero")
        b, s, _, _, lo, hi = vectors[i]
        for observed, expected in zip(
            view.locator("dd").all_text_contents(), (lo, b, hi, s), strict=True
        ):
            assert abs(float(observed) - expected) <= 1e-12 + 1e-10 * abs(expected)
    picker.focus()
    picker.blur()


def run(browser, root, attempt, bundle):
    start = time.monotonic()
    with service(root / ("lab%d" % attempt)) as (host, code, _):
        context = browser.new_context(viewport={"width": 1180, "height": 940}, accept_downloads=True)
        external = []
        errors = []

        def only_local(route):
            if urlsplit(route.request.url).netloc != host:
                external.append("unexpected network request")
                return route.abort()
            if (
                attempt == 1
                and urlsplit(route.request.url).path == "/api/v1/methods"
                and "version=" in route.request.url
            ):
                # Expose the gap between screen display and picker population.
                time.sleep(0.25)
            return route.continue_()

        context.route("**/*", only_local)
        page = context.new_page()
        page.set_default_timeout(30000)
        page.on("pageerror", lambda err: errors.append(err.name))
        page.goto("http://" + host + "/")
        page.get_by_label("Owner code").fill(code)
        page.keyboard.press("Enter")

        def press(name):
            el = page.get_by_role("button", name=name, exact=True)
            expect(el).to_be_enabled(timeout=30000)
            el.press("Enter")

        def capture(name):
            if os.getenv("LC_CAPTURES"):
                dest = Path(os.environ["LC_CAPTURES"])
                dest.mkdir(parents=True, exist_ok=True)
                size = page.viewport_size
                try:
                    # A full-page capture can tile the first viewport after a resize.
                    # Render the whole layout as a single browser viewport instead.
                    height = page.evaluate("document.documentElement.scrollHeight")
                    page.set_viewport_size({"width": size["width"], "height": height})
                    page.evaluate("""async()=>{
                      await document.fonts.ready
                      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))
                      window.scrollTo(0,0)
                    }""")
                    assert page.evaluate("""()=>
                      document.querySelectorAll("header").length===1 &&
                      document.documentElement.scrollWidth===innerWidth &&
                      document.documentElement.scrollHeight===innerHeight &&
                      document.querySelector("footer").getBoundingClientRect().bottom<=innerHeight+1
                    """)
                    page.screenshot(path=str(dest / (name + ".png")), animations="disabled")
                finally:
                    page.set_viewport_size(size)

        def check_peak(position, value, ties):
            press("Scan all fitted rows")
            peaks = page.locator(".peakRows>div").first
            expect(peaks.locator("strong")).to_have_text(value + " m")
            expect(peaks.locator("p")).to_have_text(f"Position {position} · first of {ties} tied")
            page.locator("#peakError").press("Enter")
            expect(page.locator("#locatedRow")).to_have_text(
                f"Record {position} · diagnostic position {position}"
            )
            page.locator("#backToOverview").press("Enter")
            expect(page.locator("#peakError")).to_be_focused()

        def export(name):
            press("Export")
            page.get_by_label("Export mode").select_option("full")
            # Count this operation only. Retain no URLs, IDs, response body or headers.
            requests, responses = [], []

            def reviewing(request):
                return request.method == "POST" and urlsplit(request.url).path.endswith(
                    "/exports/preview"
                )

            def sent(request):
                if reviewing(request):
                    requests.append(1)

            def received(response):
                if reviewing(response.request):
                    responses.append(response.status)

            page.on("request", sent)
            page.on("response", received)
            try:
                press("Review files")
                expect(page.locator("#save")).to_be_visible(timeout=5000)
                assert len(requests) == 1 and responses == [200]
            except AssertionError:
                print("Export preview requests", len(requests), "statuses", responses)
                raise
            finally:
                page.remove_listener("request", sent)
                page.remove_listener("response", received)
            if name == "motion.lcr":
                capture("export")
            with page.expect_download() as download:
                press("Confirm and save")
            download.value.save_as(str(root / name))
            press("Back to run")

        expect(page.locator("#catalogue")).to_contain_text("No saved datasets")
        if attempt == 1:
            press("Open Motion sample")
            press("Confirm rights and validate")
            press("Freeze version")
            press("Preview selection")
            expect(page.get_by_role("alert")).to_contain_text("MISSING_REQUIRED")
            page.get_by_label("Missing required values").select_option("complete_pairs")
            press("Preview selection")
            expect(page.locator(".counts")).to_contain_text("7present6selected5used")
            limits = page.locator(".cost", has_text="Worker memory limit")
            expect(limits).to_contain_text("320 MiB")
            expect(limits).to_contain_text("Scratch space limit · 64 MiB")
            expect(limits).not_to_contain_text("query buffer")
            capture("exclusions")
            press("Run analysis")
            expect(page.get_by_role("heading", name="2 m/s", exact=True)).to_be_visible()
            print("motion browser start to fit", round(time.monotonic() - start, 3))
            capture("motion")
            page.locator("#diagnose>summary").press("Enter")
            check_peak(1, "0", 5)
            page.locator("#diagnose>summary").press("Enter")
            export("motion.lcr")
            press("Correct record 5")
            press("Confirm rights and validate")
            press("Freeze version")
            page.get_by_label("Missing required values").select_option("complete_pairs")
            press("Preview selection")
            press("Run analysis")
            expect(page.get_by_text("Record 5 · distance (m) changed from 8 to 9.")).to_be_visible()
            expect(page.locator("#comparison")).to_contain_text("Slope changed from 2 to 2.2 m/s")
            expect(page.locator("#comparison")).to_contain_text("Intercept changed from 0 to -0.2 m")
            cursor = page.get_by_role(
                "slider", name="Predictor position along the shared range for both fits"
            )
            expect(cursor).to_have_value("100")
            values = page.locator(".fitReadout dd")
            expect(values).to_have_text(["8 m", "8.6 m", "0.6 m"])
            cursor.press("Home")
            expect(values).to_have_text(["0 m", "-0.2 m", "-0.2 m"])
            cursor.press("End")
            expect(values).to_have_text(["8 m", "8.6 m", "0.6 m"])
            cursor.blur()
            point = page.locator("#pointReview")
            point.locator("summary").press("Enter")
            point.get_by_label("Plotted observation").select_option("5")
            expect(point.locator("dd")).to_have_text(["4 s", "9 m", "8.6 m", "0.4 m"])
            expect(point.get_by_role("status")).to_contain_text("above")
            point.get_by_label("Plotted observation").blur()
            capture("correction")
            changes = [
                lambda view: view["items"][0].update(ordinal=4),
                lambda view: view.update(total=10),
                lambda view: view.update(offset=0),
                lambda view: view.update(version="A" * 26),
                lambda view: view.update(inputs=["B" * 26]),
                lambda view: view["items"][0].update(values=["4", "8"]),
                lambda view: view["items"][0].update(span=[5, 5]),
                lambda view: view.update(nextOffset=0),
            ]
            for change in changes:

                def substitute(route):
                    assert urlsplit(route.request.url).netloc == host
                    reply = route.fetch(max_redirects=0)
                    assert reply.status == 200
                    view = reply.json()
                    change(view)
                    route.fulfill(json=view)

                page.route("**/versions/*/records?offset=4&limit=8", substitute, times=1)
                press("Inspect record 5")
                window = page.locator("#observationWindow")
                expect(window.get_by_role("alert")).to_contain_text("does not match")
                expect(window.locator("table")).to_have_count(0)
                press("Return to plotted point")
                expect(page.locator("#pointSource")).to_be_focused()
            press("Inspect record 5")
            expect(page.locator("#recordHeading")).to_be_focused()
            expect(page.locator("#observationWindow tbody tr").first.locator("td")).to_have_text(
                ["5", "Line 6", "4", "9"]
            )
            press("Return to plotted point")
            expect(page.locator("#pointSource")).to_be_focused()
            point.locator("summary").press("Enter")
            page.locator("#diagnose summary").press("Enter")
            # Positions 4 and 5 have the same magnitude with opposite signs.
            check_peak(4, "-2/5", 2)
            page.locator("#position").fill("1")
            press("Show rows")
            chart = page.locator("#diagnosticRows")
            expect(chart).to_contain_text("Residual by predictor")
            expect(chart).to_contain_text("Horizontal · c1 (s)")
            expect(chart).to_contain_text("Vertical · residual (m)")
            expect(chart).to_contain_text("Residual by record")
            page.locator("#diagnose summary").press("Enter")
            export("corrected.lcr")
            for name, title in (("Assay", "B minus A"), ("Factorial", "Coefficients")):
                press("Library")
                began = time.monotonic()
                press("Open " + name + " sample")
                press("Confirm rights and validate")
                press("Freeze version")
                if name == "Assay":
                    press("Preview changes")
                    press("Freeze prepared version")
                page.locator("#designReview").check()
                if name == "Assay":
                    page.get_by_label("Missing required values").select_option("complete_cases")
                press("Preview selection")
                press("Run analysis")
                expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible(timeout=30000)
                print(name, "browser", round(time.monotonic() - began, 3))
                if name == "Factorial":
                    inspect_intervals(page)
                capture(name.lower())
                export(name.lower() + ".lcr")
        else:
            for name, title in [
                ("assay.lcr", "B minus A"),
                ("factorial.lcr", "Coefficients"),
                ("motion.lcr", "2 m/s"),
                ("corrected.lcr", "2.2 m/s"),
            ]:
                press("Replay")
                page.locator("#bundle").set_input_files(str(root / name))
                press("Inspect bundle")
                page.locator("#permit").check()
                press("Import and replay")
                expect(page.get_by_text("Fresh replay · exact match")).to_be_visible(timeout=30000)
                expect(page.get_by_role("heading", name=title, exact=True)).to_be_visible()
            capture("replay")
        page.set_viewport_size({"width": 320, "height": 700})
        page.emulate_media(color_scheme="dark", reduced_motion="reduce")
        assert page.evaluate("document.body.scrollWidth <= innerWidth")
        if attempt == 2:
            capture("narrow")
        assert not errors and not external, (errors, external)
        assert page.evaluate("!localStorage.length && !sessionStorage.length && !document.cookie")
        context.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-browser-") as d, sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-background-networking", "--disable-component-update"],
        )
        try:
            for i in (1, 2):
                run(browser, Path(d), i, None)
        finally:
            browser.close()
