"""Inspect and preserve source labels by keyboard through two conversions."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from interpretation import check_copies, clock_schema, clock_source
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
    el("byField > summary").press("Enter")
    el("fieldRecord").select_option("6")
    expect(el("traceChoice")).to_have_value("6")
    fields = el("recordFields").locator("tbody tr")
    expect(fields.nth(2).locator("td")).to_have_text(["4.200", "decimal", "m", "—"])
    expect(fields.nth(3).locator("td").first).to_have_text("mm")
    fit(page)
    return w


def observation_source(c):
    from domain import col, source

    fields = [
        col("sample", "id"),
        col(
            "reading",
            "decimal",
            scale=2,
            unit="mg/L",
            nulls=["NA"],
            nullReasons={"NA": "failed_measurement"},
        ),
        col("when", "timestamp", format="RFC3339"),
        col("comment", "text"),
        col("depth", "decimal", scale=8, unit="m"),
        *(col("replicate" + str(i), "int64", unit="s") for i in range(1, 10)),
    ]
    return source(
        c,
        [
            ["0001", "NA", "2024-02-29T23:59:59.123456-06:00", "é" * 256 + "x", "1e-8", *range(1, 10)],
            ["0002", "12.25", "2024-03-01T05:59:59.123456Z", "missing", "-1e-8", *range(10, 19)],
            ["0003", "0", "2024-03-01T05:59:59Z", "<em>data</em>", "0", *range(19, 28)],
        ],
        fields,
        "Measurements",
    )


def review_fields(browser, host, code, width):
    page, errors = open_page(browser, host, code, width, "Measurements")
    local_reads = []
    page.on(
        "request",
        lambda r: (
            local_reads.append(urlsplit(r.url).path.rsplit("/", 1)[-1]) if "/records?" in r.url else None
        ),
    )
    at = lambda name: page.locator("#" + name)
    key = lambda name: at(name).press("Enter")
    key("v0")
    with page.expect_response(
        lambda r: "/records?" in r.url and urlsplit(r.url).netloc == host
    ) as received:
        key("inspectRecords>summary")
    original = received.value.json()
    expect(at("recordHeading")).to_contain_text("1–3 of 3")
    expect(at("recordFields")).to_be_empty()
    key("byField>summary")
    pos = at("fieldPage")
    expect(pos).to_contain_text("Record 1 · Line 2 · 1–8 of 14 fields")
    region = page.get_by_role("region", name="Typed fields for record 1", exact=True)
    records = at("recordFields").locator("tbody tr")

    def cells(i):
        return records.nth(i).locator("th,td").all_text_contents()

    assert cells(0) == ["1 · sample", "0001", "id", "—", "—"], cells(0)
    assert cells(1) == ["2 · reading", "missing", "decimal", "mg/L", "failed measurement (sentinel)"], (
        cells(1)
    )
    assert cells(2) == [
        "3 · when",
        "2024-03-01T05:59:59.123456+00:00",
        "timestamp",
        "—",
        "Source offset -06:00",
    ]
    assert cells(3) == ["4 · comment", "é" * 256, "text", "—", "Prefix only · 256 characters"]
    assert cells(4) == ["5 · depth", "0.00000001", "decimal", "m", "—"]
    expect(records).to_have_count(8)
    assert region.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    fit(page)
    key("fieldNext")
    expect(pos).to_be_focused()
    expect(pos).to_contain_text("9–14 of 14 fields")
    assert cells(-1) == ["14 · replicate9", "9", "int64", "s", "—"]
    expect(at("fieldNext")).to_have_count(0)
    key("fieldBack")
    expect(pos).to_be_focused()
    search = at("fieldFind")
    search.fill("RePLiCate")
    expect(pos).to_contain_text("1–8 of 9 fields")
    key("fieldNext")
    expect(pos).to_contain_text("9–9 of 9 fields")
    assert cells(0)[0] == "14 · replicate9"
    at("fieldRecord").select_option("2")
    expect(pos).to_contain_text("Record 2 · Line 3 · 9–9 of 9 fields")
    assert cells(0)[1] == "18"
    search.fill("<em>")
    expect(pos).to_contain_text("No matching fields")
    expect(records).to_have_count(0)
    expect(at("fieldBack")).to_have_count(0)
    search.fill("MG/L")
    expect(records).to_have_count(1)
    assert cells(0) == ["2 · reading", "12.25", "decimal", "mg/L", "—"]
    search.fill("when")
    assert cells(0)[1::3] == ["2024-03-01T05:59:59.123456+00:00", "Source offset Z"]
    search.fill("depth")
    assert cells(0)[1] == "-0.00000001"
    search.fill("comment")
    assert cells(0)[1] == '"missing"'
    at("fieldRecord").select_option("3")
    assert cells(0)[1] == "<em>data</em>"
    expect(at("recordFields").locator("em")).to_have_count(0)
    key("byField>summary")
    expect(at("recordFields")).to_be_empty()
    key("byField>summary")
    expect(search).to_have_value("")
    expect(pos).to_contain_text("Record 1 · Line 2 · 1–8 of 14 fields")
    fit(page)
    assert not errors and local_reads == ["records"]
    if width == 320:
        # Preserve all page identifiers and the first displayed ordinal.
        for i, change in enumerate(
            [
                lambda r: r.update(offsets={"when": "Z"}),
                lambda r: r["missing"][0].update(reason="absent"),
                lambda r: r["missing"][0].update(column=3),
                lambda r: r["values"].__setitem__(2, "2024-02-29T23:59:59.123456+00:00"),
                lambda r: r["values"].__setitem__(4, "0.00000002"),
                lambda r: r["values"].__setitem__(0, "1"),
                lambda r: r["values"].__setitem__(3, "é" * 255 + "x"),
                lambda r: r.pop("clipped"),
                lambda r: r.update(left=[1]),
                lambda r: r.update(span=[7, 7]),
            ]
        ):
            modified = deepcopy(original)
            change(modified["items"][0])
            assert modified != original
            page.route(
                "**/versions/*/records?offset=0&limit=8",
                lambda route: route.fulfill(json=modified),
                times=1,
            )
            key("reloadRecords" if i else "recordGo")
            expect(at("observationWindow").get_by_role("alert")).to_be_focused()
            expect(at("byField")).to_have_count(0)
            expect(at("observationWindow").locator("table")).to_have_count(0)
        key("reloadRecords")
        expect(at("recordHeading")).to_be_focused()
        expect(at("observationWindow")).to_contain_text("0.00000001")
        assert not errors
        print("Ten substituted fields, offsets and source locations refused")
    page.close()


def prepare_clock(page, host):
    at = lambda name: page.locator("#" + name)
    enter = lambda name: at(name).press("Enter")
    enter("v0")
    enter("transform")
    at("newOp").select_option("cast")
    at("stepcolumn").select_option("stamp")
    at("stepType").select_option("timestamp")
    enter("reviewSteps")
    expect(at("changes")).to_contain_text("Preserve the written time offset")
    expect(at("derive")).to_be_focused()
    enter("extend")
    for number, field, name, label in [(2, "stamp", "at", "Instant"), (3, "dist", "y", "Distance")]:
        at("newOp").select_option("derive")
        at("stepid").fill(name)
        at("stepname").fill(label)
        at("node0Column").select_option(field)
        if field == "dist":
            at("stepScale").fill("1")
        enter("reviewSteps")
        expect(at("changes")).to_contain_text(f"Step {number} · Copy the source field")
        expect(at("derive")).to_be_focused()
        fit(page)
        if number == 2:
            enter("extend")
    with page.expect_response(
        lambda r: (
            urlsplit(r.url).netloc == host
            and r.url.endswith("/transforms")
            and r.request.method == "POST"
        )
    ) as accepted:
        enter("derive")
    w = accepted.value.json()
    assert [s["annotationRule"] for s in w["transform"]["steps"]] == ["field-annotations@1"] * 3
    enter("inspectRecords>summary")
    expect(at("recordHeading")).to_contain_text("1–5 of 5")
    enter("byField>summary")
    for pos, note in [
        (1, "Source offset -03:30"),
        (2, "not applicable (sentinel)"),
        (3, "Source offset Z"),
        (4, "null"),
        (5, "absent"),
    ]:
        at("fieldRecord").select_option(str(pos))
        cells = at("recordFields").locator("tbody tr")
        for i in [0, 2]:
            expect(cells.nth(i).locator("td").last).to_have_text(note)
        if pos in [2, 3]:
            reason = "failed measurement (sentinel)" if pos == 2 else "structural (blank)"
            for i in [1, 3]:
                expect(cells.nth(i).locator("td").last).to_have_text(reason)
    fit(page)
    return w


def journey(browser, folder, width):
    with service(folder) as (host, code, _):
        c = Client(host, code)
        source(c)
        observation_source(c)
        c.upload(c.dataset("Clock readings"), clock_source, clock_schema)
    with service(folder, False) as (host, code, _):
        review_fields(browser, host, code, width)
    with service(folder, False) as (host, code, _):
        page, errors = open_page(browser, host, code, width)
        page.locator("#v0").press("Enter")
        w = convert(page, host)
        assert not errors, errors
        page.close()
    with service(folder, False) as (host, code, _):
        c = Client(host, code)
        check(c, c.get("/versions/" + w["id"]))
    with service(folder, False) as (host, code, _):
        page, errors = open_page(browser, host, code, width, "Clock readings")
        clock = prepare_clock(page, host)
        assert not errors, errors
        page.close()
    with service(folder, False) as (host, code, _):
        c = Client(host, code)
        check_copies(c, c.get("/versions/" + clock["id"]))
    print("Written offsets and missing reasons matched the profile after two copies at", width)
    print(
        "Record fields, input labels, review invalidation and two keyboard conversions passed at", width
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-labels-") as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            for width in (320, 1180):
                journey(browser, Path(tmp) / str(width), width)
        finally:
            browser.close()
