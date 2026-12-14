"""Audit all pairs and the inferential limits of two saved correlations offline."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path

import association_changes as ex
from client import Client, service
from domain import close
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow
from variance_browser import pairs, table

captions = dict(
    covariance="Sample covariances", pearson="Pearson correlations", spearman="Spearman correlations"
)
uncertainty = "Uncertainty for each correlation"
complete = "Shared observations within each run"


def matrix(page, seen, study, step):
    for kind, runs in study.items():
        box = pairs(page, ex.title, *runs[::step])
        caption = captions[kind]
        origin = len(seen)
        expect(box).to_contain_text("Record 4 · m15 (°C) changed")
        expect(box).to_contain_text("Estimates changed for 15 of 120 pairs")
        expect(box.get_by_role("region", name=uncertainty, exact=True)).to_have_count(0)
        counts = table(box, complete)
        assert counts[0] == ["Complete records", "4", "4"]
        if kind == "covariance":
            assert counts[1] == ["Divisor", "3", "3"]
        all_rows = table(box, caption)
        for number in range(2, 7):
            box.locator("#changedPairsNext").press("Enter")
            expect(box.locator("#changedPairsPage .scroll")).to_be_focused()
            expect(box.locator("#changedPairsNumber")).to_have_value(str(number))
            all_rows.extend(table(box, caption))
        expect(box.locator("#changedPairsNext")).to_be_disabled()
        expected = sorted(ex.keys, key=lambda p: p[1] != 15)
        for (i, j), row in zip(expected, all_rows, strict=True):
            unit = ex.product(i, j) if kind == "covariance" else "1"
            assert row[:3] == [ex.variables[i], ex.variables[j], unit]
            close([float(x) for x in row[3:5]], [ex.expected(kind, i, j, n) for n in (0, 1)][::step])
            if kind == "spearman":
                edited = int(j == 15)
                assert row[5:] == ["0, 0", f"0, {edited}"][::step] + ["0", str(2 * edited)][::step]
        query = box.locator("#changedPairsFind")
        query.fill("m15")
        expect(box.locator("#changedPairsStatus")).to_have_text("1–15 of 15 matching entries · 120 total")
        assert table(box, caption) == all_rows[:15]
        query.fill("M15")
        box.locator("#changedPairsExact").press("Space")
        expect(box.locator("#changedPairsStatus")).to_have_text("0 of 120 entries")
        query.fill("m00")
        assert table(box, caption) == [row for row in all_rows if row[0] == "m00"]
        expect(page.locator("#pairChoice")).to_have_value("0")
        assert len(seen) == origin
        narrow(page)
    different = pairs(page, ex.title, study["pearson"][1], study["spearman"][1])
    expect(different.locator("#changedPairsView")).to_have_count(0)


def test_limits(page, study, rounded, step):
    saved, omitted, other = study
    box = pairs(page, ex.line, *saved[::step])
    estimates = table(box, captions["pearson"])[0]
    close(list(map(float, estimates[3:])), [1, ex.r][::step])
    measure = table(box, uncertainty)
    assert measure[0][1:] == ["Withheld", "2"][::step]
    assert measure[1][step] == "Withheld"
    close(list(map(float, measure[1][2 if step == 1 else 1].split(" to "))), ex.limits)
    close(float(measure[2][2 if step == 1 else 1]), ex.p)
    assert measure[3][step] == "At least four nonperfect pairs required."
    fewer = pairs(page, ex.line, *[saved[1], omitted][::step])
    expect(fewer).to_contain_text("Exploratory")
    assert table(fewer, complete)[0][1:] == ["4", "3"][::step]
    assert table(fewer, uncertainty)[2][1:][::step][1] == "Withheld"
    held = pairs(page, ex.line, *[saved[1], other][::step])
    expect(held.locator("#changedPairsView")).to_have_count(0)
    edge = pairs(page, ex.endpoint, *rounded[::step])
    expect(edge).to_contain_text("Some estimates match even though other details changed.")
    assert table(edge, captions["pearson"])[0][3:] == ["1", "1 · rounded, imperfect"][::step]
    evidence = table(edge, uncertainty)
    assert evidence[1][1:] == ["Withheld", "1 to 1"][::step]
    value = evidence[2][2 if step == 1 else 1]
    assert value.startswith("log p = ")
    close(float(value.split()[-1]), -832.46976385249434, 1e-6)
    narrow(page)


def altered(page, c, example):
    a, b = example
    source = c.get("/runs/" + a["id"] + "/compare?with=" + b["id"])
    return page.evaluate(
        """raw=>{
      const d=JSON.parse(raw);
      if(!associationComparison(d,[]))throw Error("missing paired estimates");
      const faults=[
        x=>x.reviewUnits=true,x=>x.reviewLevels=true,x=>x.reviewFilter=true,
        x=>x.reviewSampling=true,x=>x.reviewKeys=true,x=>x.reviewSpread=true,
        x=>x.differences.push("environment"),x=>x.differences.push("transform"),
        x=>x.recipes[1].columns.reverse(),x=>x.recipes[0].method="unrecognized",
        x=>x.after.mask="pairwise",x=>x.before.pairs.pop(),x=>x.after.variables.reverse(),
        x=>x.after.axisUnits[x.after.variables.at(-1)]="ms",x=>x.before.pairs[0].right="z",
        x=>x.counts[0].used++,x=>x.after.pairs.at(-1).n--,x=>x.after.pairs[0].unit="mg",
        x=>x.before.pairs[0].estimate=null,x=>x.before.pairs[0].roundedToBoundary=false
      ];
      if(d.after.pairs.length>1)faults.push(
        x=>x.before.pairs.reverse(),x=>x.after.pairs[10]=x.after.pairs[0],
        x=>x.before.pairs[1].p=0.05
      );
      if(d.after.pairs[0].divisor)faults.push(x=>x.before.pairs[0].divisor++);
      if(d.after.pairs[0].rank)faults.push(
        x=>x.after.pairs[0].rank="dense",x=>x.before.pairs[0].ties[0]++,
        x=>x.after.pairs.at(-1).differentRanks=0,x=>x.before.pairs[0].orderComparison="same"
      );
      if(d.after.pairs[0].interval)faults.push(
        x=>x.after.pairs[0].df=0,x=>x.after.pairs[0].intervalType="other",
        x=>x.after.pairs[0].interval[0]=-2,x=>x.after.pairs[0].p=0,
        x=>x.before.pairs[0].p=0.01,x=>x.before.pairs[0].reason=""
      );
      if(d.after.pairs[0].roundedToBoundary)faults.push(
        x=>delete x.after.pairs[0].roundedToBoundary,x=>delete x.after.pairs[0].logP
      );
      for(const change of faults){
        const copy=structuredClone(d),tables=[];
        change(copy);
        if(associationComparison(copy,tables)||tables.length)throw Error("Accepted "+change.toString());
      }
      return faults.length;
    }""",
        json.dumps(source, allow_nan=False),
    )


def check(page, seen, c):
    wide = ex.matrix(c)
    test = ex.inference(c)
    rounded = ex.rounded(c)
    for width, step in ((320, 1), (1180, -1)):
        page.set_viewport_size(dict(width=width, height=840))
        page.emulate_media(color_scheme="dark" if width == 320 else "light")
        matrix(page, seen, wide, step)
        print(width, "all 360 pairs, ties, axes and page controls checked", flush=True)
        test_limits(page, test, rounded, step)
        print(width, "observed, withheld and rounded results checked", flush=True)
    total = sum(altered(page, c, example) for example in [*wide.values(), test[0], rounded])
    print(total, "altered comparisons refused", flush=True)
    assert total == 128
    assert all(m == "GET" for m, path in seen if path.endswith(("/jobs", "/replays", "/exports")))


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-pair-edits-") as tmp,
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
