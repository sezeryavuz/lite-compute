"""Preserve different line endings through the form and keyboard selection."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path

from client import Client, service
from formats import col
from playwright.sync_api import expect, sync_playwright
from unit_labels_browser import fit, open_page

title = "Quoted observations"
labels = ["A\r\nB", "A\nB"]
display = [r'"A\r\nB"', r'"A\nB"']
raw = b'n,arm,note\r\n1,"A\r\nB",missing\r\n2,"A\nB",NA\r\n3,"A\nB",""\r\n4,"A\nB",<em>test</em>\r\n'
schema = dict(
    format="csv",
    columns=[
        col("n", "int64", unit="m"),
        col("arm", "category", levels=labels, reference=labels[0]),
        col("note", "text", nulls=["NA"]),
    ],
)


def run(browser, host, code, width):
    page, errors = open_page(browser, host, code, width, title)
    at = lambda name: page.locator("#" + name)
    press = lambda name: at(name).press("Enter")
    recipe = lambda: json.loads(at("recipe").input_value())
    jobs = []
    validated = []

    def sent(r):
        if r.method == "POST" and r.url.endswith("/jobs"):
            jobs.append(r.post_data_json)
        if r.method in ("PUT", "POST") and r.url.endswith("/schema"):
            validated.append(r.post_data_json)

    page.on("request", sent)
    press("v0")
    expect(at("population")).to_contain_text("CRLF")
    expect(at("population").locator("em")).to_have_count(0)
    table = at("population").locator("tbody tr")
    for i, note in enumerate(['"missing"', "missing", '""', "<em>test</em>"]):
        cells = table.nth(i).locator("td")
        expect(cells.nth(2)).to_have_text(display[min(i, 1)])
        expect(cells.nth(3)).to_have_text(note)
    at("inspectRecords").locator("summary").first.press("Enter")
    expect(at("observationWindow")).to_contain_text("Line 2–3")
    expect(at("observationWindow")).to_contain_text(display[0])
    at("method").select_option("welch@1.0.2")
    at("group").select_option("arm")
    at("level0").select_option(index=1)
    at("level1").select_option(index=2)
    assert recipe()["contrast"] == labels
    at("method").select_option("norm@1.0.0")
    at("x").select_option("n")
    at("binary64").check()
    press("addFilter")
    at("filter0Key").select_option("arm")
    at("filter0Op").select_option("eq")
    options = at("filter0ValueSource")
    for i, count in enumerate((1, 3)):
        if not options.evaluate("e=>e.open"):
            options.locator("summary").press("Enter")
        choice = at("filter0ValueRecord" + str(i + 1))
        expect(choice).to_contain_text(display[i])
        fit(page)
        choice.press("Enter")
        expect(at("filter0Value")).to_be_focused()
        expect(at("filter0Value")).to_have_value(display[i])
        assert at("filter0Value").evaluate("e=>e.readOnly")
        assert recipe()["where"] == [dict(column="arm", op="eq", value=labels[i])]
        fit(page)
        press("preview")
        expect(at("population")).to_contain_text(f"4present{count}selected{count}used")
        expect(at("execute")).to_contain_text(display[i])
        if not i:
            press("editSelection")
            press("filter0ValueClear")
            expect(at("filter0Value")).to_be_editable()
            assert recipe()["where"][0]["value"] == ""
    press("run")
    expect(at("verify")).to_be_visible(timeout=30000)
    assert len(jobs) == 1 and jobs[0]["where"][0]["value"] == labels[1]
    press("again")
    expect(at("filter0Value")).to_have_value(display[1])
    assert recipe()["where"][0]["value"] == labels[1]
    fit(page)
    page.get_by_role("button", name="Library", exact=True).press("Enter")
    page.get_by_role("button", name=title, exact=True).press("Enter")
    press("replace0")
    at("file").set_input_files(dict(name="example.csv", mimeType="text/csv", buffer=raw))
    at("confirm").check()
    press("review")
    expect(at("columnChoices")).to_contain_text("preserved exactly")
    fit(page)
    at("acceptSchema").check()
    press("fullCheck")
    expect(at("note")).to_be_visible(timeout=30000)
    assert validated == [schema], validated
    assert not errors
    page.close()


def saved_groups(c):
    # Include visually indistinguishable line endings and null-like labels.
    data = raw + b"5,missing,x\r\n6,<em>arm</em>,x\r\n"
    data += "7,AB,x\r\n8,A\u200bB,x\r\n9,A\u00a0B,x\r\n10,A\u2066B,x\r\n".encode()
    version = c.upload(
        c.dataset("Group labels"),
        data,
        dict(schema, columns=[schema["columns"][0], col("arm", "text"), schema["columns"][2]]),
    )
    c.fit(
        version,
        dict(
            method="describe@1.0.2",
            response="n",
            group="arm",
            missing="available_cases",
            floatReview=True,
        ),
    )


def review_groups(browser, host, code, width):
    page, errors = open_page(browser, host, code, width, "Group labels")
    for name in ["run0", "diagnose>summary", "readPage"]:
        page.locator("#" + name).press("Enter")
    box = page.locator("#diagnosticRows")
    expect(box.locator("#diagnosticPosition")).to_be_focused()
    expect(box).to_contain_text("CRLF")
    expect(box.locator("em")).to_have_count(0)
    headers = box.locator("table thead th").all_text_contents()
    rows = box.locator("table tbody tr").evaluate_all(
        "rs=>rs.map(r=>Array.from(r.cells,c=>c.textContent))"
    )
    assert headers[:4] == ["Position", "Record", "Group", "Value (m)"], headers
    seen = {int(r[headers.index("Record")]): r[headers.index("Group")] for r in rows}
    assert all(r[0] == str(i) and r[1] == r[3] for i, r in enumerate(rows, 1))
    expected = [display[0], *[display[1]] * 3, '"missing"', "<em>arm</em>"]
    expected.extend(["AB", r'"A\u200bB"', r'"A\u00a0B"', r'"A\u2066B"'])
    assert len(rows) == len(expected) and seen == dict(enumerate(expected, 1)), seen
    fit(page)
    assert not errors
    page.close()


def split_groups(c):
    from domain import independent, method_id, source

    arms = ["A minus B", "C"]
    rows = [(f"id-{i}", arms[i // 45], 1 + i % 45 + 100 * (i // 45)) for i in range(90)]
    version = source(
        c, rows, [col("id", "id"), col("arm", "text"), col("n", "int64", unit="m")], "Group pages"
    )
    r = c.fit(
        version,
        dict(
            method=method_id("welch"),
            response="n",
            group="arm",
            contrast=arms,
            design=independent,
            floatReview=True,
        ),
    )
    e = r["result"]["estimates"]
    assert e["estimate"] == -100 and e["df"] == 88
    assert [e["groups"][g]["mean"] for g in arms] == [23, 123]


def page_groups(browser, host, code, width):
    page, errors = open_page(browser, host, code, width, "Group pages")

    def press(name):
        page.locator("#" + name).press("Enter")

    press("run0")
    expect(page.locator(".split h2").first).to_have_text('"A minus B" minus C')
    press("diagnose>summary")
    press("readPage")
    charts = page.locator("#pagePlots")
    switch = page.get_by_label("Group shown in these plots")
    expect(charts).to_contain_text("Group · A minus B · 40 of 45")
    expect(switch).to_have_count(0)
    press("detailsNext")
    expect(charts).to_contain_text("Group · A minus B · 5 of 45")
    data = page.get_by_role("region", name="Diagnostic positions and records", exact=True)
    expect(data.locator("tbody tr").first.get_by_role("rowheader")).to_have_text("41")
    expect(data.locator("tbody tr").last.get_by_role("rowheader")).to_have_text("80")
    assert data.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
    expect(switch.locator("option")).to_have_text(["A minus B", "C"])
    switch.select_option(label="C")
    expect(charts).to_contain_text("Group · C · 35 of 45")
    expect(charts.locator("figure").first.locator("circle")).to_have_count(35)
    choice = page.locator("#detailRecord")
    expect(choice.locator("option").nth(4)).to_have_text("Position 45 · record 45 · A minus B")
    expect(choice.locator("option").nth(5)).to_have_text("Position 46 · record 46 · C")
    fit(page)
    press("detailsNext")
    expect(charts).to_contain_text("Group · C · 10 of 45")
    expect(switch).to_have_count(0)
    press("detailsBack")
    expect(charts).to_contain_text("Group · A minus B · 5 of 45")
    press("detailsBack")
    expect(charts).to_contain_text("Group · A minus B · 40 of 45")
    fit(page)
    assert not errors
    page.close()


def contrasts(c):
    from domain import independent, method_id

    design = dict(response="n", group="arm", design=independent, floatReview=True, contrast=labels)
    schema = dict(
        format="csv",
        columns=[
            col("id", "id"),
            col("arm", "category", levels=labels, reference=labels[0]),
            col("n", "int64", unit="m"),
        ],
    )
    dataset = c.dataset("Two line endings")
    # Three units per group. The first mean stays 3. The other goes
    # from 9 to 10 after the final value changes from 11 to 14.
    samples = [f'{i + 1},"{labels[i % 2]}",{amount}\r\n' for i, amount in enumerate([1, 7, 3, 9, 5, 11])]
    data = ("id,arm,n\r\n" + "".join(samples)).encode()
    v = c.upload(dataset, data, schema)
    w = c.upload(dataset, data.replace(b",11\r\n", b",14\r\n"), schema, parent=v["id"])
    welch = [c.fit(version, dict(design, method=method_id("welch"))) for version in (v, w)]
    for i, run in enumerate(welch):
        result = run["result"]["estimates"]
        assert result["estimate"] == -6 - i
        assert [result["groups"][label]["mean"] for label in labels] == [3, 9 + i]
    ranks = c.fit(v, dict(design, method=method_id("mann_whitney")))
    est = ranks["result"]["estimates"]
    assert est["estimate"] == est["statistic"] == 0 and est["calculation"] == "exact"
    assert abs(est["p"] - 2 / 20) < 1e-12
    return [r["id"] for r in [*welch, ranks]]


def review_contrasts(browser, host, code, width, ids):
    page, errors = open_page(browser, host, code, width, "Two line endings")
    reference, current, ranks = ids

    def open_run(key):
        page.get_by_role("button", name="Inspect " + key[:8], exact=True).press("Enter")
        expect(page.locator("#compareRuns")).to_be_visible()

    def press(key):
        page.locator("#" + key).press("Enter")

    open_run(current)
    comparison = " minus ".join(display)
    expect(page.locator(".split h2").first).to_have_text(comparison)
    outcome = page.locator(".split .panel").first
    expect(outcome).to_contain_text("CRLF")
    summary = outcome.locator("table").first
    for name in display:
        expect(summary.get_by_text(name, exact=True)).to_be_visible()
    press("diagnose>summary")
    press("readPage")
    charts = page.locator("#pagePlots")
    switch = page.get_by_label("Group shown in these plots")
    expect(switch.locator("option")).to_have_text(display)
    for i, name in enumerate(display):
        switch.select_option(label=name)
        expect(charts).to_contain_text("Group · " + name)
        expect(charts).to_contain_text("3 of 3")
        expect(charts.locator("figure")).to_have_count(2)
        expect(charts.locator("figure").first).to_contain_text("Value by normal quantile")
        expect(charts.locator("figure").first.locator("circle")).to_have_count(3)
        expect(charts).to_contain_text("from 7 to 14" if i else "from 1 to 5")
        data = page.get_by_role("region", name="Diagnostic positions and records", exact=True)
        expect(data.locator("table tbody tr")).to_have_count(6)
        assert data.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        expect(data.get_by_role("columnheader", name="Normal quantile", exact=True)).to_have_count(1)
        expect(data.get_by_role("rowheader", name="1", exact=True)).to_have_count(1)
        if width == 320:
            expect(data.locator("tbody tr").first.locator("span.compactLabel").first).to_be_visible()
        fit(page)
    press("diagnose>summary")
    press("compareRuns")
    page.locator("#reference").select_option(reference)
    press("checkDifference")
    diff = page.locator("#difference")
    expect(diff.get_by_role("heading", name=comparison, exact=True)).to_be_visible()
    groups = diff.get_by_role("region", name="Group comparison")
    rows = groups.locator("tbody tr").evaluate_all("rs=>rs.map(r=>Array.from(r.cells,c=>c.textContent))")
    assert [r[0] for r in rows] == display, rows
    assert [list(map(float, r[1:])) for r in rows] == [[3, 3, 3, 3], [3, 3, 9, 10]]
    fit(page)
    press("reopen")
    open_run(ranks)
    expect(outcome).to_contain_text(" versus ".join(display))
    for name in display:
        plot = outcome.get_by_role("img", name="Empirical distribution · " + name, exact=False)
        expect(plot).to_be_visible()
        expect(outcome.get_by_role("heading", name=name, exact=True)).to_be_visible()
    fit(page)
    assert not errors
    page.close()


def change(c):
    d = c.dataset("Label correction")
    v = c.upload(d, raw, schema)
    w = c.upload(d, raw.replace(b"A\r\nB", b"A\nB"), schema, parent=v["id"])
    recipe = dict(
        method="norm@1.0.0", x="n", floatReview=True, where=[dict(column="arm", op="eq", value=labels[1])]
    )
    a, b = (c.fit(version, recipe) for version in (v, w))
    for r, n, squares in ((a, 3, 29), (b, 4, 30)):
        assert r["result"]["counts"] == dict(total=4, selected=n, used=n)
        assert abs(r["result"]["estimates"]["value"] - squares**0.5) < 1e-12
    return a["id"]


def compare(browser, host, code, width, ref):
    page, errors = open_page(browser, host, code, width, "Label correction")
    at = lambda name: page.locator("#" + name)
    at("run0").press("Enter")
    at("compareRuns").press("Enter")
    at("reference").select_option(ref)
    at("checkDifference").press("Enter")
    box = at("difference")
    # No sampling key was supplied. This comparison uses file order.
    expect(box).to_contain_text("Record 1 · arm changed from", timeout=20000)
    expect(box).to_contain_text("Compared source positions.")
    expect(box).to_contain_text("Estimate changed from 5.385165 to 5.477226 m")
    assert all(s in box.inner_text() for s in display)
    box.get_by_text("Changed positions", exact=True).press("Enter")
    table = box.get_by_role("region", name="Record changes")
    for s in display:
        expect(table.get_by_text(s, exact=True)).to_be_visible()
    population = box.get_by_role("region", name="Study populations")
    for row, count in enumerate((3, 4)):
        expect(population.locator("tbody tr").nth(row).locator("td").last).to_contain_text(str(count))
    fit(page)
    assert not errors
    page.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-quoted-") as folder:
        root = Path(folder) / "library"
        with service(root) as (host, code, _):
            c = Client(host, code)
            c.upload(c.dataset(title), raw, schema)
            reference = change(c)
            saved_groups(c)
            contrast_runs = contrasts(c)
            split_groups(c)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
            try:
                for width in (320, 1180):
                    with service(root, False) as (host, code, _):
                        run(browser, host, code, width)
                    with service(root, False) as (host, code, _):
                        compare(browser, host, code, width, reference)
                    with service(root, False) as (host, code, _):
                        review_groups(browser, host, code, width)
                    with service(root, False) as (host, code, _):
                        review_contrasts(browser, host, code, width, contrast_runs)
                    with service(root, False) as (host, code, _):
                        page_groups(browser, host, code, width)
                    print(
                        width,
                        "quoted categories, saved contrasts and paged group plots passed",
                    )
            finally:
                browser.close()
