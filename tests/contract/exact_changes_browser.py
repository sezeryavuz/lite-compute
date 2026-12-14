"""Read tiny rational changes and exclusions from the saved studies."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path

import exact_changes as ex
from client import Client, service
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow
from variance_browser import pairs, table


def inspect(box, step, expected):
    records = table(box, "Values in each summary")
    assert [r[1:][::step] for r in records] == expected
    data = table(box, "Exact differences")
    assert [r[0] for r in data] == ["Minimum", "Maximum", "Sum", "Mean"]
    return [r[1:] for r in data]


def tiny(page, runs, step):
    box = pairs(page, ex.large, *runs[::step])
    expect(box).to_contain_text("Record 1000 · distance (m) changed")
    expected = [
        ("999999999", "999999999", "0"),
        ("999999999", "999999999.000001", "0.000001"),
        ("999999999000", "999999999000.000001", "0.000001"),
        ("999999999", "999999999000000001/1000000000", "1/1000000000"),
    ]
    results = inspect(box, step, [["1000", "1000"], ["0", "0"]])
    for row, (before, after, delta) in zip(results, expected, strict=True):
        assert row[:2] == [before, after][::step]
        assert row[-1] == ("-" if step == -1 and delta != "0" else "") + delta
    current = table(page.locator("main"), "Exact values in m")
    assert current[-1][1] == (ex.ratio(ex.origin + ex.increment) if step == 1 else ex.ratio(ex.origin))
    narrow(page)


def sample(page, cases, step):
    saved, full, subset, units = cases
    base, correction, outside = saved

    def display(other):
        return pairs(page, ex.study, *[base, other][::step])

    same = [["5", "5"], ["1", "1"]]
    revised = inspect(display(correction), step, same)
    assert revised[-1] == [*["4", "4.2"][::step], "0.2" if step == 1 else "-0.2"]
    still = display(outside)
    expect(still).to_contain_text("All four summary values agree")
    assert all(r[-1] == "0" for r in inspect(still, step, same))
    wide = inspect(display(full), step, [["5", "6"], ["1", "1"]])
    assert wide[-1] == [*["4", "25/3"][::step], "13/3" if step == 1 else "-13/3"]
    short = inspect(display(subset), step, [["5", "4"], ["1", "0"]])
    assert short[2] == ["20", "20", "0"]
    assert short[3] == [*["4", "5"][::step], str(step)]
    blocked = display(units)
    expect(blocked.get_by_role("region", name="Exact differences", exact=True)).to_have_count(0)
    assert table(blocked, "Measurement units") == [["distance", *["m", "cm"][::step]]]
    narrow(page)


def altered(page, c, runs):
    a, b = runs
    d = c.get("/runs/" + a["id"] + "/compare?with=" + b["id"])
    return page.evaluate(
        """raw=>{
      const d=JSON.parse(raw);
      if(!exactSummaryComparison(d))throw Error("Expected exact changes");
      const faults=[
        x=>x.before.sum="0/1",x=>x.after.mean=x.before.mean,
        x=>x.before.min="1000000000/1",x=>x.after.max="-1/1",
        x=>x.after.min="hello",x=>x.before.max="1/0",x=>x.after.sum="1/"+"9".repeat(129),
        x=>x.reviewUnits=true,x=>x.reviewKeys=true,x=>x.reviewFilter=true,
        x=>x.methods[1]="ols1@1.0.0",x=>x.after.n++,x=>x.after.missing++,
        x=>x.counts[0].used--,x=>x.differences.push("environment"),
        x=>x.differences.push("mapping"),x=>x.after.unit="cm",x=>x.recipes[0].y="c1",
        x=>{x.after.unit=x.before.unit="K";for(const s of x.schemas)s.columns[1].unit="K"}
      ];
      for(const f of faults){
        const bad=structuredClone(d);
        f(bad);
        if(exactSummaryComparison(bad))throw Error("Accepted "+f.toString());
      }
      return faults.length;
    }""",
        json.dumps(d, allow_nan=False),
    )


def check(page, seen, c):
    readings = ex.tiny(c)
    motion = ex.motion(c)
    for width, step in ((320, 1), (1180, -1)):
        page.set_viewport_size(dict(width=width, height=810))
        page.emulate_media(color_scheme="dark" if width == 320 else "light")
        tiny(page, readings, step)
        sample(page, motion, step)
        print(width, "one-billionth, fractions, selections, skipped value and units checked", flush=True)
    assert altered(page, c, readings) == 19
    print("19 altered exact summaries refused")
    assert all(m == "GET" for m, path in seen if path.endswith(("/jobs", "/replays", "/exports")))


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-exact-edits-") as tmp,
        service(Path(tmp) / "library") as (host, code, _),
        sync_playwright() as pw,
    ):
        c = Client(host, code)
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            errors, seen = [], []
            page = local(browser, c, errors, seen)
            check(page, seen, c)
            assert not errors
        finally:
            browser.close()
