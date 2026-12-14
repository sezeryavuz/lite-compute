"""A corrected response changes more than one margin. A new reference blocks direct odds comparison."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import tempfile
from pathlib import Path

import count_changes as ex
from client import Client, service
from domain import close
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow
from variance_browser import pairs, table

changes = "Changed cells and denominators"
residuals = "Changed cells and residuals"


def odds(page, saved, step):
    zero, one, renamed = saved
    view = pairs(page, ex.renamed, *[zero, one][::step])
    expect(view).to_contain_text("A relative to B. Event · yes · Other outcome · no")
    fixed = table(view, "Fixed margins")
    assert fixed == (
        [["A", "0", "2", "1", "1"], ["B", "2", "1", "1", "2"]]
        if step == 1
        else [["A", "1", "1", "0", "2"], ["B", "1", "2", "2", "1"]]
    )
    fields = table(view, "Conditional odds")
    assert fields[0][1:][::step][0] == "0 · boundary"
    close(float(fields[0][1:][::step][1]), math.sqrt(3))
    close(list(map(float, fields[2][1:][::step])), [2 / 5, 1])
    for prior in (zero, one):
        held = pairs(page, ex.renamed, *[prior, renamed][::step])
        expect(held).to_contain_text("The reference outcome changed.")
        assert table(held, "Study choices") == [["Other outcome", *["no", "deferred"][::step]]]
        expect(held).not_to_contain_text("Estimate stayed")
        expect(held).not_to_contain_text("Estimate changed")
        expect(held.get_by_role("region", name="Conditional odds", exact=True)).to_have_count(0)


def correction(page, seen, study, step):
    freq, tests, intervals, opposite = study
    view = pairs(page, ex.correction, *freq[::step])
    before = len(seen)
    expect(view).to_contain_text("Changed counts or labels · 2.")
    expect(view).to_contain_text("Unchanged counts with different denominators · 38.")
    keys = [json.dumps(ex.arms[-1]), "yes"]
    rows = table(view, changes)
    assert rows[0][:6] == keys + ["7", "6"][::step] + ["12", "12"]
    close(list(map(float, rows[0][6:])), [7 / 12, 6 / 12][::step])
    expect(view.locator("table i")).to_have_count(0)
    pick = view.locator("#changedCellsChoice")
    pick.select_option("column")
    row = table(view, changes)[0]
    assert row[4:6] == ["140", "139"][::step]
    close(list(map(float, row[6:])), [7 / 140, 6 / 139][::step])
    view.locator("#changedCellsNext").press("Enter")
    expect(view.locator("#changedCellsPage .scroll")).to_be_focused()
    assert table(view, changes)[-2][:6] == [ex.arms[-2], "yes", "7", "7", *["140", "139"][::step]]
    pick.select_option("total")
    assert table(view, changes)[-2][4:] == ["240", "240", str(7 / 240), str(7 / 240)]
    search = view.locator("#changedCellsFind")
    search.fill("__proto__")
    assert len(table(view, changes)) == 2
    search.fill(keys[0])
    assert table(view, changes)[0][:2] == keys
    # The saved table's display filter remains separate.
    expect(page.locator("#byLevelStatus")).to_have_text("1–20 of 40 entries")
    assert len(seen) == before
    narrow(page)
    q = pairs(page, ex.correction, *tests[::step])
    fields = table(q, "Independence tests")
    statistic = 19 * (1 / 139 + 1 / 101)
    close(list(map(float, fields[0][1:])), [0, statistic][::step])
    close(list(map(float, fields[2][1:])), [0, math.sqrt(statistic / 240)][::step])
    last = table(q, residuals)[0]
    assert last[:2] == keys
    r = (6 - 139 / 20) / math.sqrt(139 / 20)
    close(list(map(float, last[4:6])), [7, 139 / 20][::step])
    close(list(map(float, last[6:])), [0, r / math.sqrt(19 / 20 * 101 / 240)][::step])
    q.locator("#changedCellsChoice").select_option("pearsonResiduals")
    close(list(map(float, table(q, residuals)[0][6:])), [0, r][::step])
    w = pairs(page, ex.correction, *intervals[::step])
    result = table(w, "Wilson intervals")
    assert result[0] == ["Events", *["140", "139"][::step]]
    close(list(map(float, result[2][1:])), [140 / 240, 139 / 240][::step])
    assert result[3][1:] == [
        " to ".join(map(str, run["result"]["estimates"]["interval"])) for run in intervals[::step]
    ]
    held = pairs(page, ex.correction, intervals[1], opposite)
    expect(held.get_by_role("region", name="Wilson intervals", exact=True)).to_have_count(0)
    assert table(held, "Study choices") == [["Event", "yes", "no"]]
    expect(held).not_to_contain_text("Estimate changed")


def unknown(page, study, step):
    profiles, tables, subset = study
    view = pairs(page, ex.fewer, *profiles[::step])
    records = table(view, "Records and units")
    assert [r[1:] for r in records] == [
        ["5", "5"],
        ["4", "3"][::step],
        ["3", "3"],
        ["1", "1"],
        ["1", "1"],
    ]
    assert table(view, "Column completeness")[-1] == ["flag", *["5", "4"][::step], *["0", "1"][::step]]
    freq = pairs(page, ex.fewer, *tables[::step])
    assert table(freq, "Denominators") == [
        ["Eligible", *["4", "3"][::step]],
        ["Unknown", *["1", "2"][::step]],
    ]
    changed = table(freq, changes)
    assert len(changed) == 4
    assert changed[0] == ["R", "yes", *["1", "0"][::step], *["2", "1"][::step], *["0.5", "0"][::step]]
    review = pairs(page, ex.fewer, tables[-1], subset)
    expect(review).to_contain_text("Exploratory")
    only = table(review, changes)
    assert len(only) == 4 and all(x[3] == "Absent" for x in only[:2])
    assert only[0][:2] == ["R", "no"]


def altered(page, c, example):
    a, b = example
    source = c.get("/runs/" + a["id"] + "/compare?with=" + b["id"])
    return page.evaluate(
        """raw=>{
      const d=JSON.parse(raw);
      const original=pairedCounts(d,[]);
      if(!original)throw Error("Missing count comparison");
      // Matching is by the two labels, even when the current cells
      // arrive in a different order from the reference.
      if(d.after.cells||d.after.expected){
        const shuffled=structuredClone(d);
        if(d.after.cells)shuffled.after.cells.reverse();
        else for(const k of ["rows","table","expected","standardized","pearsonResiduals"])
          shuffled.after[k].reverse();
        if(pairedCounts(shuffled,[])!==original)throw Error("Cell order affected matching");
      }
      const faults=[
        x=>x.reviewKeys=true,x=>x.reviewUnits=true,x=>x.reviewLevels=true,x=>x.reviewFilter=true,
        x=>x.reviewSampling=true,x=>x.reviewSpread=true,x=>x.schemas[1].columns.pop(),
        x=>x.counts[0].used--,x=>x.counts[1].total--,x=>x.differences.push("environment"),
        x=>x.differences.push("categories"),x=>x.differences.push("transform"),
        x=>x.methods.pop(),x=>x.recipes[1].group="new",x=>x.recipes[1].method="old"
      ];
      if(d.before.cells)faults.push(
        x=>x.after.cells.pop(),x=>x.after.cells[1]=x.after.cells[0],
        x=>x.after.rowMargins["__proto__"]++,x=>x.after.cells[0].row=0.2,
        x=>x.after.cells[1].column=null,x=>x.before.cells[0].total=0,
        x=>x.after.unknown++,x=>x.before.eligible++,x=>x.after.cells[0].n=-1
      );
      if(d.before.expected)faults.push(
        x=>x.before.rows[0]="unknown",x=>x.after.table.pop(),x=>x.before.expected[0].pop(),
        x=>x.after.standardized[0][1]=null,x=>x.after.df--,x=>x.before.columns[1]=x.before.columns[0]
      );
      if(d.before.reference)faults.push(
        x=>x.after.event="deferred",x=>x.before.reference="other",x=>x.after.rows.reverse(),
        x=>x.after.estimate=-1,x=>x.recipes[1].fixedMargins=false
      );
      if(d.before.events)faults.push(
        x=>x.before.denominator--,x=>x.after.events++,x=>x.before.interval.pop(),
        x=>x.recipes[1].event="no"
      );
      if(d.before.complete)faults.push(
        x=>x.after.complete++,x=>x.before.duplicates++,x=>x.after.missing.flag=4,
        x=>x.before.unknownUnitKeys--,x=>x.recipes[1].columns.reverse()
      );
      for(const change of faults){
        const copy=structuredClone(d);
        change(copy);
        if(pairedCounts(copy,[]))throw Error("Accepted "+change.toString());
      }
      return faults.length;
    }""",
        json.dumps(source, allow_nan=False),
    )


def check(page, seen, c):
    saved = ex.odds(c)
    study = ex.corrected(c)
    missed = ex.unknown(c)
    simple = ex.labels(c)
    for width, step in ((320, 1), (1180, -1)):
        page.set_viewport_size(dict(width=width, height=840))
        page.emulate_media(color_scheme="dark" if width == 320 else "light")
        odds(page, saved, step)
        print(width, "matched and renamed odds checked", flush=True)
        correction(page, seen, study, step)
        unknown(page, missed, step)
        labels = pairs(page, ex.replacement, *simple[::step])
        rows = table(labels, changes)
        assert [r[1] for r in rows] == ["Z", '"Z "'][::step]
        assert rows[0][2:4] == ["1", "Absent"] and rows[1][2:4] == ["Absent", "1"]
        narrow(page)
        print(
            width, "unit counts, eligibility, event choice, residuals and fractions checked", flush=True
        )
    rejects = sum(altered(page, c, example) for example in [*study[:3], saved[:2], missed[0]])
    assert rejects == 104
    print(rejects, "altered comparisons refused", flush=True)
    assert all(m == "GET" for m, path in seen if path.endswith(("/jobs", "/replays", "/exports")))


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-table-edits-") as tmp,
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
