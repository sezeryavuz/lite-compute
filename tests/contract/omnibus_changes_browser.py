"""Verify every group, the tie correction and variance-choice comparisons."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import omnibus_changes as ex
from client import Client, service
from domain import close
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow
from variance_browser import pairs, table
from variance_controls_browser import review


def tests(box, kinds, indices):
    field = table(box, "One-way tests")
    assert [r[0] for r in field[:4]] == ["F", "Numerator df", "Denominator df", "p-value"]
    means = table(box, "Group means in m")
    assert sorted(r[0] for r in means) == sorted(ex.labels)
    eta = "anova" in kinds
    assert len(field) == 4 + eta
    for slot, (method, i) in enumerate(zip(kinds, indices, strict=True)):
        wanted = ex.target(i)
        close([float(row[slot + 1]) for row in field[:4]], wanted[method][:4])
        if eta:
            value = field[4][slot + 1]
            if method == "anova":
                close(float(value), wanted[method][4])
            else:
                assert value == "Classical only"
        for row in means:
            j = ex.labels.index(row[0])
            assert row[1:3] == ["5", "5"]
            close(float(row[3 + slot]), wanted["means"][j])
            close(list(map(float, row[5 + slot].split(" to "))), wanted["limits"][j])
    expect(box).to_contain_text("cannot identify which pairs differ")


def compare(page, saved, renamed, step):
    for name in ex.methods:
        view = pairs(page, ex.title, *saved[name][::step])
        expect(view).to_contain_text("Record 11 · y (m) changed")
        if name == "kruskal":
            assert sorted(table(view, "Group membership")) == sorted(
                [[key, "5", "5"] for key in ex.labels]
            )
            ranks = table(view, "Kruskal–Wallis tests")
            fields = {r[0]: r[1:] for r in ranks}
            expected_order = ["H", "Degrees of freedom", "Tie correction", "p-value"]
            assert len(ranks) == len(fields) == len(expected_order)
            for i, col in enumerate([0, 1][::step]):
                close([float(fields[key][col]) for key in expected_order], ex.target(i)[name])
        else:
            tests(view, [name, name], [0, 1][::step])
    for i in (0, 1):
        order = ["anova", "welch_anova"][::step]
        same = pairs(page, ex.title, *[saved[k][i] for k in order])
        expect(same).to_contain_text("Uncertainty on the same observations")
        tests(same, order, [i, i])
    hold = pairs(page, ex.title, *[saved["welch_anova"][1], renamed][::step])
    expect(hold).to_contain_text("The set of groups changed.")
    members = table(hold, "Group membership")
    assert ["C", *["5", "Absent"][::step]] in members and ['"C "', *["Absent", "5"][::step]] in members
    expect(hold.get_by_role("region", name="One-way tests", exact=True)).to_have_count(0)
    mixed = pairs(page, ex.title, *[saved["anova"][1], saved["welch_anova"][0]][::step])
    expect(mixed).not_to_contain_text("Uncertainty on the same observations")
    expect(mixed.get_by_role("region", name="One-way tests", exact=True)).to_have_count(0)
    narrow(page)


def altered(page, c, example):
    a, b = example
    source = c.get("/runs/" + a["id"] + "/compare?with=" + b["id"])
    return page.evaluate(
        """raw=>{
      const d=JSON.parse(raw);
      const variance=d.methods[0]!==d.methods[1];
      const check=variance?varianceEvidence:omnibusComparison;
      if(!check(d))throw Error("missing comparison");
      const faults=[
        x=>x.reviewSampling=true,x=>x.reviewLevels=true,x=>x.reviewSpread=true,x=>x.reviewFilter=true,
        x=>x.reviewKeys=true,x=>x.reviewUnits=true,x=>x.differences.push("environment"),
        x=>x.differences.push("unknown"),x=>x.after.unit="other",x=>x.after.statistic=null,
        x=>x.after.statistic=-1,x=>x.before.p=0,x=>x.counts[0].used--,
        x=>x.recipes[1].group="other",x=>x.recipes[1].method="unreviewed"
      ];
      if(d.before.df1)faults.push(x=>x.after.df1++,x=>x.before.df2=0,
        x=>x.after.groups.A.variance=0,x=>x.before.groups["__proto__"].n--,
        x=>x.after.groups.C.interval.reverse(),x=>x.before.groups.A.mean=null);
      else faults.push(x=>x.after.df--,x=>x.before.tieCorrection=0,
        x=>x.after.tieCorrection=2,x=>x.before.groups.A--);
      if(d.before.etaSquared)faults.push(x=>x.before.etaSquared=5,x=>x.recipes[0].commonVariance=false);
      else if(d.before.df1)faults.push(x=>x.after.etaSquared=.5);
      if(variance)faults.push(x=>x.after.groups.A.mean++,x=>x.versions[0]="other",
        x=>x.differences.push("typed"),x=>x.after.workingOrigin=900);
      if(d.before.workingOrigin)faults.push(x=>delete x.after.workingOrigin,
        x=>x.after.groups.C.intervalFromOrigin.reverse(),x=>delete x.before.groups.A.meanFromOrigin);
      for(const change of faults){
        const bad=structuredClone(d);
        change(bad);
        if(check(bad))throw Error("Accepted "+change.toString());
      }
      return faults.length;
    }""",
        json.dumps(source, allow_nan=False),
    )


def check(page, seen, c):
    saved, renamed = ex.study(c)
    shifted = ex.translated(c)
    for width, step in ((320, 1), (1180, -1)):
        page.set_viewport_size(dict(width=width, height=840))
        page.emulate_media(color_scheme="dark" if width == 320 else "light")
        compare(page, saved, renamed, step)
        offsets = pairs(page, ex.translated_title, *shifted[::step])
        expect(offsets).to_contain_text("working origin and an offset")
        shown = table(offsets, "Group means in °C")
        for row in shown:
            j = ex.labels.index(row[0])
            for slot, i in enumerate([0, 1][::step]):
                prefix = str(ex.base + 1) + " + "
                mean = row[slot + 3]
                assert mean.startswith(prefix)
                close(float(mean[len(prefix) :]), ex.target(i)["means"][j] - 1)
                interval = row[slot + 5].split(" to ")
                assert all(endpoint.startswith(prefix) for endpoint in interval)
                close(
                    [float(v[len(prefix) :]) for v in interval],
                    [x - 1 for x in ex.target(i)["limits"][j]],
                )
        print(width, "means, individual limits, omnibus tests, renamed group and tie checked", flush=True)
    rejects = sum(
        altered(page, c, case)
        for case in [*saved.values(), shifted, [saved["anova"][0], saved["welch_anova"][0]]]
    )
    print(rejects, "altered comparisons refused", flush=True)
    assert rejects == 116
    assert all(m == "GET" for m, path in seen if path.endswith(("/jobs", "/replays", "/exports")))
    jobs = []

    def requested(req):
        if req.method == "POST" and urlsplit(req.url).path.endswith("/jobs"):
            jobs.append(req.post_data_json)

    page.on("request", requested)
    # The second review can bring an earlier run onto the second history page.
    review(page, jobs, ex.title, saved["welch_anova"][1], ex.choice("anova"))
    page.set_viewport_size(dict(width=320, height=840))
    review(page, jobs, ex.title, saved["anova"][1], ex.choice("welch_anova"))
    print("Two fresh variance reviews, including independence and conversion", flush=True)


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-group-edits-") as tmp,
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
