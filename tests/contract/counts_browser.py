"""Review whole analytical tables using keyboard controls on a saved run."""

# SPDX-License-Identifier: Apache-2.0
import math
import tempfile
from pathlib import Path

import count_examples as ex
from client import Client, service
from domain import close, col, independent, method_id, source
from playwright.sync_api import expect, sync_playwright
from replay_browser import enter, local, narrow
from variance_browser import table


def events(c):
    # Given two successes and two members in the first group, fixed-margin
    # chances of zero, one and two events are 3/10, 6/10 and 1/10.
    rows = [("a", "A", "yes"), ("b", "A", "yes"), ("c", "A", "no"), ("d", "B ", "no"), ("e", "B ", "no")]
    fields = [col("id", "id"), col("arm", "text"), col("event", "text")]
    data = source(c, rows, fields, "Endpoint labels")
    spec = dict(response="event", event="yes", design=independent)
    w = c.fit(data, dict(method=method_id("wilson"), **spec))
    f = c.fit(
        data,
        dict(method=method_id("fisher"), group="arm", contrast=["B ", "A"], fixedMargins=True, **spec),
    )
    e = f["result"]["estimates"]
    assert (e["table"], e["estimate"], e["boundary"]) == ([[0, 2], [2, 1]], 0, True)
    close([e["p"], w["result"]["estimates"]["estimate"]], [4 / 10, 2 / 5])
    return w, f


def inspect(page, title, run):
    enter(page, "Library")
    enter(page, title)
    enter(page, "Inspect " + run["id"][:8])
    expect(page.locator("#verify")).to_be_visible(timeout=30000)
    narrow(page)


def jump(page, key, n):
    box = page.locator("#" + key + "Number")
    box.fill(str(n))
    box.press("Enter")
    expect(page.locator("#" + key + "Page .scroll").first).to_be_focused()
    narrow(page)


def check_counts(page, seen, run):
    inspect(page, "Declared levels", run)
    start = len(seen)
    el = lambda suffix: page.locator("#byLevel" + suffix)
    rows = lambda: table(page, "Frequencies")
    status = el("Status")
    expect(status).to_have_text("1–20 of 10000 entries")
    expect(el("Prev")).to_be_disabled()
    assert rows()[0][:5] == ["G00", "V00", "2", "2", "3"]
    assert rows()[1] == ["G00", "V01", "0", "2", "0", "0", "No denominator", "0"]
    el("Next").press("Enter")
    expect(status).to_have_text("21–40 of 10000 entries")
    assert rows()[0][:2] == ["G00", "V20"]
    el("Prev").press("Enter")
    assert rows()[-1][:2] == ["G00", "V19"]
    jump(page, "byLevel", 500)
    expect(el("Next")).to_be_disabled()
    last = rows()
    assert last[-3][1] == "__proto__"
    assert last[-2][1] == "<i>end</i>"
    assert last[-1] == ["G99", '"<i>end</i> "', "3", "4", "3", "0.75", "1", "0.5"]
    expect(el("Page").locator("i")).to_have_count(0)
    for bad in ("501", "0", "1.5", ""):
        el("Number").fill(bad)
        el("Go").press("Enter")
        expect(status).to_contain_text("Choose a whole page from 1 to 500")
        expect(el("Number")).to_be_focused()
        assert rows() == last
    find = el("Find")
    find.fill("unobserved")
    expect(status).to_have_text("0 of 10000 entries")
    expect(el("Go")).to_be_disabled()
    expect(el("Page")).to_contain_text("No matches")
    find.fill("<i>END")
    expect(status).to_have_text("1–20 of 200 matching entries · 10000 total")
    el("Exact").press("Space")
    expect(el("Page")).to_contain_text("No matches")
    find.fill(last[-1][1])
    expect(status).to_have_text("1–20 of 100 matching entries · 10000 total")
    jump(page, "byLevel", 5)
    assert rows()[-1] == last[-1]
    find.fill("__proto__")
    assert rows()[1] == ["G01", "__proto__", "0", "0", "0", "No denominator", "No denominator", "0"]
    narrow(page)
    assert len(seen) == start


def check_one_way(page, seen, run):
    inspect(page, "Sample labels", run)
    start = len(seen)
    jump(page, "byLevel", 500)
    assert table(page, "Frequencies")[-1] == [
        "all",
        "sample9999",
        "1",
        "10000",
        "1",
        "0.0001",
        "1",
        "0.0001",
    ]
    page.get_by_label("Find a value", exact=True).fill("sample7048")
    assert table(page, "Frequencies") == [
        ["all", "sample7048", "1", "10000", "1", "0.0001", "1", "0.0001"]
    ]
    assert len(seen) == start


def check_profile(page, seen, run):
    inspect(page, "Wide patterns", run)
    start = len(seen)
    expect(page.locator("main")).to_contain_text(
        "25 records fell beyond the limit of 1000 distinct patterns"
    )
    expect(page.locator("main")).to_contain_text("513 distinct units · 513 repeated")
    jump(page, "byColumn", 10)
    assert table(page, "Counts by column")[-1] == [ex.variables[-1], "513", "513"]
    page.locator("#byColumnFind").fill("measurement_000")
    assert table(page, "Counts by column") == [[ex.variables[0], "514", "512"]]
    jump(page, "byGroup", 4)
    choice = page.locator("#byGroupChoice")
    choice.select_option("199")
    expect(page.locator("#byGroupStatus")).to_have_text("61–71 of 71 entries")
    assert table(page, "Missing values by group")[-1] == ["G70", "14", "0", "14", "0", "0", "7"]
    assert table(page, "Unknown group counts") == [["Unknown", "1", "0", "1", "0", "0", "1"]]
    page.locator("#byGroupFind").fill("G70")
    assert table(page, "Missing values by group") == [["G70", "14", "0", "14", "0", "0", "7"]]
    choice.select_option("0")
    assert table(page, "Unknown group counts")[0][-1] == "0"
    masks = lambda: table(page, "Missing patterns")
    assert masks()[0] == ["No missing columns", "2"]
    jump(page, "byPattern", 50)
    last = ", ".join(x for j, x in enumerate(ex.variables) if 999 & (1 << (j % 10)))
    assert masks()[-1] == [last, "1"]
    pick = page.locator("#byPatternChoice")
    pick.select_option("complete")
    assert masks() == [["No missing columns", "2"]]
    pick.select_option("199")
    expect(page.locator("#byPatternStatus")).to_have_text("1–20 of 488 matching entries · 1000 total")
    jump(page, "byPattern", 25)
    assert len(masks()) == 8 and masks()[-1] == [last, "1"]
    narrow(page)
    assert len(seen) == start


def check_cells(page, seen, run):
    inspect(page, "Balanced margins", run)
    start = len(seen)
    jump(page, "byCell", 5)
    name = "Observed and expected counts"
    last = table(page, name)[-1]
    assert last[:4] == ["G09", "V09", "11", "10"]
    close(list(map(float, last[4:])), [1 / math.sqrt(10), 1 / math.sqrt(8.1)])
    page.locator("#byCellFind").fill("G09")
    row = table(page, name)
    assert len(row) == 10 and row[-1] == last
    close(list(map(float, row[0][4:])), [-1 / math.sqrt(10), -1 / math.sqrt(8.1)])
    assert len(seen) == start


def check_events(page, w, f):
    inspect(page, "Endpoint labels", w)
    main = page.locator("main")
    expect(main).to_contain_text("Event · yes")
    expect(main).to_contain_text("2 events among 5 eligible units")
    inspect(page, "Endpoint labels", f)
    expect(main.get_by_role("heading", name='"B " relative to A', exact=True)).to_be_visible()
    expect(main).to_contain_text("Conditional odds ratio for yes versus no")
    expect(main).to_contain_text("A zero cell places the estimate at a boundary.")
    assert table(page, "Observed counts") == [['"B "', "0", "2"], ["A", "2", "1"]]


def run(browser, c):
    studies = [case(c) for case in [ex.counts, ex.one_way, ex.patterns, ex.independence]]
    w, f = events(c)
    for width, palette in [(320, "dark"), (1180, "light")]:
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        page.set_viewport_size(dict(width=width, height=800))
        page.emulate_media(color_scheme=palette)
        for check, result in zip(
            (check_counts, check_one_way, check_profile, check_cells), studies, strict=True
        ):
            check(page, seen, result)
        check_events(page, w, f)
        narrow(page)
        assert not errors
        page.close()
        print(
            width, palette, "two 10000-entry tables, 1000 masks, 100 residuals and event labels verified"
        )


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-counts-") as tmp,
        service(Path(tmp) / "library", profile="laptop") as (host, code, _),
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            run(browser, Client(host, code))
        finally:
            browser.close()
