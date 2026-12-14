"""Separate effects, eligibility, direction, and sampling units on a saved comparison."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import tempfile
from pathlib import Path

import contrast_changes as ex
from client import Client, service
from domain import close
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow
from variance_browser import pairs, table


def rank_view(page, title, a, b, step):
    box = pairs(page, title, *[a, b][::step])
    data = table(box, "Rank calculations")
    values = {r[0]: r[1:][::step] for r in data}
    assert len(values) == len(data)
    if values["Calculation"][1] == "Withheld":
        assert values["Two-sided p"][1] == "Withheld"
        expect(box).to_contain_text("requires a reviewed permutation procedure")
    expect(box).not_to_contain_text("Estimate stayed")
    return values


def held(box):
    for name in ("Rank calculations", "Mean differences"):
        expect(box.get_by_role("region", name=name, exact=True)).to_have_count(0)
    expect(box).not_to_contain_text("Estimate changed")
    expect(box).not_to_contain_text("Estimate stayed")
    return table(box, "Study choices")


def ranks(page, small, larger, paired, step):
    independent, reverse = small
    d = rank_view(page, ex.independent_title, *independent, step)
    assert d["Calculation"] == ["exact", "Withheld"] and d["Mann–Whitney U"] == ["0", "0.5"]
    assert d["Tied observations"] == ["0", "1"]
    close(float(d["Two-sided p"][0]), 2 / 20)
    close(list(map(float, d["Estimated probability"])), [0, 1 / 18])
    out = pairs(page, ex.independent_title, *[independent[1], reverse][::step])
    assert held(out) == [["First level", *["A", "B"][::step]], ["Second level", *["B", "A"][::step]]]
    large, fewer = larger
    d = rank_view(page, ex.large_title, *large, step)
    assert d["First group n"] == d["Second group n"] == ["20", "20"]
    assert d["Tied observations"] == ["0", "1"] and d["Calculation"] == ["asymptotic"] * 2
    close(list(map(float, d["Estimated probability"])), [0, 1 / 800])
    d = rank_view(page, ex.large_title, large[0], fewer, step)
    assert d["First group n"] == ["20", "19"] and d["Calculation"] == ["asymptotic", "Withheld"]
    assert d["Estimated probability"] == ["0", "0"]
    _, signed, precise = paired
    d = rank_view(page, ex.paired_title, *signed, step)
    assert d["Complete pairs"] == ["4", "4"] and d["Ranked pairs"] == ["4", "3"]
    assert d["Zero differences"] == ["0", "1"] and d["Tied magnitudes"] == ["0", "0"]
    assert d["Positive rank sum"] == ["10", "6"] and d["Negative rank sum"] == ["0", "0"]
    assert d["Rank-biserial correlation"] == ["1", "1"] and d["Calculation"] == ["exact", "Withheld"]
    close(float(d["Two-sided p"][0]), 2 / 16)
    changed = pairs(page, ex.paired_title, *[signed[1], precise][::step])
    assert held(changed) == [["Decimal places for differences", *["0", "1"][::step]]]


def means(page, ctr, visits, trim, step):
    one, ref = ctr
    for title, saved in [(ex.reference_title, one), (ex.paired_title, visits), (ex.trim_title, trim)]:
        box = pairs(page, title, *saved[::step])
        data = table(box, "Mean differences")
        d = {r[0]: r[1:][::step] for r in data}
        assert len(d) == len(data)
        trimmed = title == ex.trim_title
        if trimmed:
            rows = table(box, "Trimmed means in m")
            assert rows == [
                ["A", "10", "10", "6", "6", *["5.5", "4.5"][::step]],
                ["B", "10", "10", "6", "6", "5.5", "5.5"],
            ]
        elif title == ex.paired_title:
            assert d["Complete pairs"] == ["4", "4"]
            close(
                list(map(float, d["Paired standardized difference dz"])),
                [x / math.sqrt(5 / 3) for x in (2.5, 1.5)],
            )
        else:
            assert d["Measurements"] == ["4", "4"]
            expect(box).to_contain_text("Mean minus 1 m")
        name = ("Trimmed mean difference" if trimmed else "Mean difference") + " · m"
        fields = [name, "Standard error · m", "Degrees of freedom", "t statistic", "Two-sided p"]
        for i in (0, 1):
            wanted = (
                ex.profile(-i, math.sqrt(85 / 30), 10)
                if trimmed
                else ex.profile(2.5 - i, math.sqrt(5 / 12), 3)
            )
            close(
                [float(d[k][i]) for k in fields]
                + list(map(float, d["95% interval · m"][i].split(" to "))),
                wanted,
            )
    review = pairs(page, ex.reference_title, *[one[1], ref][::step])
    assert held(review) == [["Reference value", *["1 m", "2 m"][::step]]]
    narrow(page)


def altered(page, c, example):
    a, b = example
    source = c.get("/runs/" + a["id"] + "/compare?with=" + b["id"])
    return page.evaluate(
        """raw=>{
      const d=JSON.parse(raw);
      if(!contrastStudy(d))throw Error("missing comparison");
      const faults=[
        x=>x.reviewSampling=true,x=>x.reviewFilter=true,x=>x.reviewLevels=true,
        x=>x.reviewUnits=true,x=>x.reviewKeys=true,x=>x.reviewSpread=true,
        x=>x.differences.push("environment"),x=>x.differences.push("method"),
        x=>x.after.unit="other",x=>x.after.statistic=null,x=>x.before.estimate=null,
        x=>x.recipes[1].design.unitKey="unverified",x=>x.counts[0].used--,
        x=>x.before.alternative="greater",x=>x.after.groups.other={n:1},x=>x.before.p=0
      ];
      if(d.before.interval)faults.push(x=>x.after.se=0,x=>x.before.interval.reverse(),
        x=>x.after.confidence=.9,x=>x.after.df=0);
      else faults.push(x=>x.before.ties=-1,x=>x.before.continuityCorrection=true,
        x=>x.after.calculation="exact",x=>x.before.interval=[0,1],x=>x.before.ties=99);
      if(d.before.zeros!=null)faults.push(x=>x.after.zeros=0,x=>x.after.positiveRank--,
        x=>x.before.precision++,x=>x.after.independentUnits++,x=>x.before.convention="different");
      if(d.before.null===.5)faults.push(x=>x.after.statistic++,x=>x.before.estimate=.6);
      if(d.before.reference)faults.push(x=>x.after.reference="2");
      if(d.before.trimmedMeans)faults.push(x=>x.before.effectiveSizes[0]--,
        x=>x.after.trimmedMeans.pop(),x=>x.after.trim=0.5);
      if(d.before.dz)faults.push(x=>x.before.dz=null,x=>x.after.independentUnits=3);
      for(const f of faults){
        const copy=structuredClone(d);
        f(copy);
        if(contrastStudy(copy))throw Error("Accepted "+f.toString());
      }
      return faults.length;
    }""",
        json.dumps(source, allow_nan=False),
    )


def check(page, seen, c):
    small, large, paired, one, trim = ex.ranks(c), ex.asymptotic(c), ex.paired(c), ex.one(c), ex.trim(c)
    for width, step in ((320, 1), (1180, -1)):
        page.set_viewport_size(dict(width=width, height=840))
        page.emulate_media(color_scheme="dark" if width == 320 else "light")
        ranks(page, small, large, paired, step)
        print(width, "exact, asymptotic, withheld and changed ranking decisions passed", flush=True)
        means(page, one, paired[0], trim, step)
        print(width, "paired, one-sample and trimmed effects passed", flush=True)
    rejected = sum(altered(page, c, case) for case in [small[0], large[0], *paired[:2], one[0], trim])
    print(rejected, "altered comparisons refused", flush=True)
    assert rejected == 138
    assert all(m == "GET" for m, path in seen if path.endswith(("/jobs", "/replays", "/exports")))


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-contrast-edits-") as tmp,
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
