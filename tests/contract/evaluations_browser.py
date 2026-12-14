"""Review the final evaluation, gaps and discrete cutoffs through keyboard controls."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import evaluation_examples as ex
from client import Client, service
from compare_evaluations import endpoint
from playwright.sync_api import expect, sync_playwright
from replay_browser import enter, local, narrow
from variance_browser import pairs, table

label = "Find changed evaluations"
tableName = "Distribution changes"


def open_changes(page, title, a, b, reads):
    number = len(reads)
    box = pairs(page, title, a, b)
    expect(box.get_by_role("button", name=label)).to_be_visible()
    assert len(reads) == number
    enter(page, label)
    heading = box.locator("#evalHeading")
    expect(heading).to_be_focused()
    assert len(reads) == number + 1
    assert reads[-1] == (a["id"], {"with": [b["id"]], "limit": ["20"], "offset": ["0"]})
    narrow(page)
    return box


def saved_row(page, position):
    page.locator("#diagnose>summary").press("Enter")
    page.locator("#position").fill(str(position))
    page.locator("#readPage").press("Enter")
    expect(page.locator("#diagnosticPosition")).to_be_focused()
    label = "Diagnostic positions and records"
    (r,) = table(page, label)
    headers = page.get_by_role("region", name=label).locator("thead th").all_text_contents()
    assert headers[:4] == ["Position", "Record", "Input", "Value (1)"]
    assert r[:2] == [str(position)] * 2
    narrow(page)
    return dict(zip(headers, r, strict=True))


def last(page, runs, reads, reverse):
    box = open_changes(page, ex.long_title, *runs, reads)
    expect(box).to_contain_text("Upper tail · P(X > input)")
    expect(box).to_contain_text("The preview values agree, but the full diagnostic records differ.")
    expect(box).to_contain_text("10000 positions evaluated in both runs")
    (row,) = table(box, tableName)
    outputs = ["3 → 0.0625", "4 → 0 (exact boundary)"]
    if reverse:
        outputs.reverse()
    assert row == ["10000", *outputs, "Input and result"], row
    box.get_by_text("Evaluation sources", exact=True).press("Enter")
    for r in runs:
        expect(box).to_contain_text(r["result"]["hashes"]["diagnostics"])
    expect(box.locator("#evalNext")).to_have_count(0)
    r = saved_row(page, 10000)
    assert r["Value (1)"] == ("0.0625" if reverse else "0 (exact boundary)")
    assert r["Input"] == ("3" if reverse else "4")


def counts(page, runs, reads):
    box = open_changes(page, ex.many_title, *runs, reads)
    expect(box).to_contain_text("Inputs changed at 401. Resolved results changed at 400.")
    expect(box).to_contain_text("Smallest count with lower tail at least the input probability")
    first = table(box, tableName)
    assert len(first) == 20 and first[0][0] == "1" and first[-1][0] == "20"
    assert all(row[-1] == "Input and result" for row in first)
    assert all(row[1:3] == ["0.25 → 0", "0.250001 → 1"] for row in first)
    enter(page, "Next page")
    expect(box.locator("#evalHeading")).to_have_text("Listed positions 21–40 of 401")
    assert reads[-1][1]["offset"] == ["20"]
    assert table(box, tableName)[0][0] == "21"
    enter(page, "Previous page")
    expect(box.locator("#evalHeading")).to_be_focused()
    assert table(box, tableName) == first
    jump = box.locator("#evalNumber")
    count = len(reads)
    for value in ("0", "1.5", "22"):
        jump.fill(value)
        jump.press("Enter")
        expect(jump).to_be_focused()
        expect(box).to_contain_text("Choose a whole page from 1 to 21.")
        assert len(reads) == count
    jump.fill("21")
    jump.press("Enter")
    expect(box.locator("#evalHeading")).to_have_text("Listed positions 401–401 of 401")
    assert reads[-1][1]["offset"] == ["400"]
    assert table(box, tableName) == [["401", "0.5 → 1", "0.75 → 1", "Input only"]]
    expect(box.locator("#evalNext")).to_have_count(0)
    jump.fill("20")
    enter(page, "Go to page")
    expect(box.locator("#evalHeading")).to_have_text("Listed positions 381–400 of 401")
    assert table(box, tableName)[-1][0] == "400"
    narrow(page)


def gaps(page, runs, reads):
    box = open_changes(page, ex.gap_title, *runs, reads)
    expect(box).to_contain_text("Reference only · 1 · Current only · 1.")
    assert table(box, tableName) == [
        ["2", "1 → 0.5", "Not evaluated", "Reference only"],
        ["3", "1 → 0.5", "3 → 0.25", "Input and result"],
        ["4", "Not evaluated", "1 → 0.5", "Current only"],
    ]


def tiny(page, runs, reads):
    box = open_changes(page, ex.tail_title, *runs, reads)
    (row,) = table(box, tableName)
    assert row[0] == "1" and row[-1] == "Input and result"
    for text, log in zip(row[1:3], [-800, -801], strict=True):
        assert "Positive, below normal range" in text
        assert abs(float(text.split("Natural log ")[1]) - log) <= 1e-6
    assert all("boundary" not in v for v in row)
    r = saved_row(page, 1)
    assert r["Value (1)"] == "Positive, below normal range"
    assert r["Input"] == "1602" and abs(float(r["Natural log"]) + 801) <= 1e-6
    expect(page.locator("#diagnosticRows")).to_contain_text("Read the natural log")
    narrow(page)


def interrupted(page, c, runs, other):
    a, b = runs
    pattern = "**/diagnostics/changes?*"
    box = pairs(page, ex.gap_title, a, b)

    def busy(route):
        assert urlsplit(route.request.url).netloc == c.host
        route.fulfill(status=429, json={"error": {"code": "CAPACITY", "message": "busy"}})

    page.route(pattern, busy, times=1)
    enter(page, label)
    expect(box.get_by_role("alert")).to_contain_text("library is busy")
    expect(box.get_by_role("region", name=tableName)).to_have_count(0)
    saved = c.get(endpoint(a, b) + "&limit=20&offset=0")

    def bad(route):
        assert urlsplit(route.request.url).netloc == c.host
        route.fulfill(json=dict(saved, versions=saved["versions"][::-1]))

    page.route(pattern, bad, times=1)
    enter(page, "Retry comparison")
    expect(box.get_by_role("alert")).to_contain_text("could not be verified")
    expect(box.get_by_role("region", name=tableName)).to_have_count(0)
    enter(page, "Retry comparison")
    expect(box.locator("#evalHeading")).to_be_focused()
    assert len(table(box, tableName)) == 3
    delayed = []
    page.route(pattern, lambda route: delayed.append(route), times=1)
    enter(page, "Compare with current")
    with page.expect_request(pattern):
        enter(page, label)
    expect(box).to_contain_text("Checking both complete evaluation files")
    page.locator("#reference").select_option(other["id"])
    expect(box).to_be_empty()
    assert len(delayed) == 1 and urlsplit(delayed[0].request.url).netloc == c.host
    with page.expect_response(pattern):
        delayed[0].fulfill(json=saved)
    enter(page, "Compare with current")
    expect(box).to_contain_text("Read these evaluations separately")
    assert table(box, "Distribution settings")[1] == ["Operation", "cdf", "survival"]
    expect(box.locator("#evaluationReport")).to_have_count(0)
    expect(box.get_by_role("region", name=tableName)).to_have_count(0)
    narrow(page)
    print("Busy, mismatched version, retry, late response and changed operation checked")


def alterations(page, c, a, b):
    report = c.get(endpoint(a, b) + "&offset=0&limit=20")
    diff = c.get("/runs/" + a["id"] + "/compare?with=" + b["id"] + "&match=study")
    count = page.evaluate(
        """([p,diff])=>{
      const check=v=>validEvaluationPage(v,diff,p.runs,p.sha256[1],0);
      if(!check(p))throw Error("control rejected");
      const edits=[
        v=>v.runs.reverse(),v=>v.versions.reverse(),v=>v.sha256.reverse(),
        v=>v.sha256[0]="0".repeat(64),v=>v.sha256[1]="0".repeat(64),
        v=>v.evaluated.pop(),v=>v.evaluated[0]--,v=>v.alignment="unique",
        v=>v.operation="cdf",v=>v.distribution="norm",v=>v.method="distribution@1.0.4",
        v=>v.unit="cm",v=>v.limit=50,v=>v.offset=20,v=>v.items.pop(),
        v=>v.items[0].record++,v=>v.items[0].record=0,
        v=>v.items[0].before=null,v=>v.items[0].after=null,
        v=>v.items[0].change="input",v=>v.items[0].change="current_only",
        v=>v.items[0].before.record=0,v=>v.items[0].after.record++,
        v=>v.items[0].before.input=1.5,v=>v.items[0].after.input="<b>0</b>",
        v=>v.items[0].before.value=2,v=>v.items[0].before.value=0,
        v=>v.items[0].before.boundary=false,v=>v.items[0].before.reason="unknown",
        v=>v.items[0].after.logValue=-800,v=>v.items[0].after.value=null,
        v=>v.items[0].after.value=1,v=>delete v.items[0].after.boundary,
        v=>v.items[0].after.boundary=false,v=>v.items[0].after.extra=true,
        v=>v.items[0].after.input=v.items[0].before.input,
        v=>v.items[0].before.logValue=4,v=>v.items[0].before.input=-1
      ];
      for(const k of ["total","shared","referenceOnly","currentOnly","inputChanges","outputChanges","unresolved"]){
        edits.push(v=>v[k]++,v=>v[k]--,v=>v[k]=0.5);
      }
      for(const [i,edit] of edits.entries()){
        const copy=structuredClone(p);
        edit(copy);
        if(check(copy))throw Error("accepted alteration "+i);
      }
      return edits.length;
    }""",
        [report, diff],
    )
    assert count == 59
    print(count, "altered evaluation pages refused")


def check(page, c):
    _, large = ex.last(c)
    _, many = ex.counts(c)
    _, log = ex.tails(c)
    versions, selected = ex.gaps(c)
    other = c.fit(versions[0], ex.calculation("f", "cdf", df1=2, df2=2))
    repeat = c.fit(versions[0], selected[0]["recipe"])
    reads = []

    def requests(request):
        url = urlsplit(request.url)
        if url.path.endswith("/diagnostics/changes"):
            assert url.netloc == c.host and request.method == "GET"
            reads.append((url.path.split("/")[-3], parse_qs(url.query)))

    page.on("request", requests)
    for width in (320, 1180):
        page.set_viewport_size(dict(width=width, height=810))
        page.emulate_media(color_scheme="dark" if width == 320 else "light")
        last(page, large if width == 320 else large[::-1], reads, width != 320)
        counts(page, many, reads)
        gaps(page, selected, reads)
        tiny(page, log, reads)
        box = open_changes(page, ex.gap_title, selected[0], repeat, reads)
        expect(box).to_contain_text("No changed or unresolved evaluations")
        expect(box.get_by_role("region", name=tableName)).to_have_count(0)
        narrow(page)
        print(
            width,
            "keyboard review of final edit, cutoff pages, gaps, log tails and unchanged values passed",
        )
    interrupted(page, c, selected, other)
    alterations(page, c, *large)


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-evaluations-browser-") as tmp,
        service(Path(tmp) / "library") as (host, code, _),
        sync_playwright() as pw,
    ):
        c = Client(host, code)
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            errors, seen = [], []
            page = local(browser, c, errors, seen)
            check(page, c)
            assert not errors
            assert all(method == "GET" for method, path in seen if "/runs/" in path)
        finally:
            browser.close()
