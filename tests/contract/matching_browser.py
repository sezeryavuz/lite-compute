"""Check the pivot stop and review by keyboard at both layout widths."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path

from ancestry import rows
from client import Client, service
from formats import col
from interface import Checked
from matching import decimal_cast, unknown, visits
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


def comparison(browser, folder):
    recipe = dict(
        method="profile@1.0.1", columns=["subject"], design=dict(kind="unknown", unitKey="subject")
    )
    with service(folder) as (host, code, _):
        c = Checked(host, code)
        series = []
        for kind, keys in [("id", [" ", " "]), ("float64", [2**53 + 1, 2**53])]:
            d = c.dataset("Comparison " + kind)
            name = col("subject", kind, **({} if kind == "id" else dict(unit="1")))
            spec = dict(format="csv", columns=[name, col("label", "text")], floatReview=kind == "float64")
            results = []
            for i, k in enumerate(keys):
                raw = ("subject,label\n" + str(k) + "," + ("R" if i else "L") + "\n").encode()
                v = c.upload(d, raw, spec)
                if kind == "float64":
                    v = c.transform(v, [decimal_cast])
                results.append(c.fit(v, recipe))
            detail = c.get("/runs/" + results[0]["id"] + "/compare?with=" + results[1]["id"])
            assert detail["rowChanges"]["alignment"] == ("non_unique" if kind == "id" else "unverified")
            series.append((kind, results[0]["id"], detail["basis"]))
    for width in (320, 1180):
        for kind, first, basis in series:
            # Each isolated browser needs its own one-time owner code.
            with service(folder, False) as (host, code, _):
                page, errors = open_page(browser, host, code, width, "Comparison " + kind)
                el = lambda name: page.locator("#" + name)
                el("run0").press("Enter")
                if kind == "id":
                    expect(page.locator("main")).to_contain_text(
                        "0 distinct units · 0 repeated · 1 unidentified"
                    )
                    expect(page.locator("main")).to_contain_text(
                        "Missing and blank keys count as unidentified"
                    )
                el("compareRuns").press("Enter")
                el("reference").select_option(first)
                el("checkDifference").press("Enter")
                box = el("difference")
                expect(box).to_contain_text("Position 1", timeout=20000)
                message = box.inner_text()
                assert message.count(basis) == 1 and message.index(basis) < message.index("Position 1")
                assert "positions only" in message and "matched by" not in message
                fit(page)
                assert not errors
                page.close()
        print("Blank ID and recast adjacent integers identified as positional comparisons at", width)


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
            comparison(browser, Path(tmp) / "comparison")
        finally:
            browser.close()
