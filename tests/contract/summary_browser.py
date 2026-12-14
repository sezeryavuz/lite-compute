"""Read aligned grouped results and hypothesis adjustments across immutable versions."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import tempfile
import time
from pathlib import Path

import summary_examples as ex
from client import Client, service
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow
from variance_browser import pairs, table

group_title = "Group sizes and measurements"
spread_title = "Medians, spread and flags"
adjustment_title = "Changed probabilities"


def temperatures(page, runs, reverse):
    view = pairs(page, ex.title, *runs[::reverse])
    expect(view).to_contain_text("Location in °C, spread in deltaC")
    expect(view).to_contain_text("Variance uses n − 1")
    rows = {r[0]: r[1:] for r in table(view, group_title)}
    assert rows[ex.label] == ["5", "5"] + ["3", "5"][::reverse] + [
        str(math.sqrt(k / 4)) for k in (10, 130)[::reverse]
    ]
    assert rows[json.dumps(ex.hidden)] == ["1", "1", "9", "9", "Undefined", "Undefined"]
    assert rows["__proto__"] == ["1", "1", "7", "7", "Undefined", "Undefined"]
    flags = {r[0]: r[1:] for r in table(view, spread_title)}
    assert flags[ex.label] == ["3", "3", "2", "2"] + ["0", "1"][::reverse]
    assert not view.locator("table b").count()
    view.get_by_text("Other quantities by group", exact=True).press("Enter")
    details = table(view, "Other quantities for " + ex.label)
    assert details[2] == ["Sum", "Withheld", "Withheld"]
    assert details[3] == ["Variance · deltaC^2"] + ["2.5", "32.5"][::reverse]
    assert details[-1] == ["Upper fence", "7", "7"]
    narrow(page)


def limit_checks(page, descriptions, subset, divisor, moments):
    reduced = pairs(page, ex.title, descriptions[1], subset)
    expect(reduced).to_contain_text("No rows")
    rows = {r[0]: r[1:] for r in table(reduced, group_title)}
    assert rows["__proto__"] == ["1", "No rows", "7", "No rows", "Undefined", "No rows"]
    assert rows[ex.label][:4] == ["5", "5", "5", "5"]
    held = pairs(page, ex.title, descriptions[1], divisor)
    assert ["Variance divisor", "Sample · n − 1", "Population · n"] in table(held, "Study choices")
    assert not held.get_by_role("region", name=group_title).count()
    view = pairs(page, ex.title, *moments)
    assert len(table(view, group_title)) == 3
    assert not view.get_by_role("region", name=spread_title).count()


def origin(page, runs, reverse):
    view = pairs(page, "Nearby positions", *runs[::reverse])
    expect(view).to_contain_text("working origin and an offset")
    medians = [str(ex.origin) + " + " + d for d in ("1.5", "2")]
    assert table(view, spread_title) == [
        ["all"] + medians[::reverse] + ["1.5", "0.75"][::reverse] + ["0", "1"][::reverse]
    ]


def adjustments(page, bh, holm, swapped, reverse):
    view = pairs(page, ex.family_title, *bh[::reverse])
    expect(view).to_contain_text("Original probabilities changed for 1 test.")
    expect(view).to_contain_text(
        "Adjusted probabilities changed for 2 tests, including 1 with unchanged input."
    )
    rows = table(view, adjustment_title)
    assert len(rows) == 2 and not view.locator("table b").count()
    assert rows[0][:3] == [ex.question, "5e-324", "5e-324"]
    for text, scale in zip(rows[0][3:], (1.5, 3)[::reverse], strict=True):
        assert text.startswith("ln p = ")
        assert abs(float(text.split()[-1]) - (math.log(scale) - 1074 * math.log(2))) <= 1e-6
    assert (
        rows[1]
        == [ex.question + " B"]
        + ["5e-324", "0.25"][::reverse]
        + [rows[0][3:][::reverse][0], "0.375"][::reverse]
    )
    standard = pairs(page, ex.family_title, *holm[::reverse])
    assert table(standard, adjustment_title) == [
        [ex.question + " B"] + ["5e-324", "0.25"][::reverse] + ["1.5e-323", "0.5"][::reverse]
    ]
    held = pairs(page, ex.family_title, bh[1], swapped)
    assert ["First changed hypothesis · position 1", ex.question, "Third"] in table(held, "Study choices")
    assert not held.get_by_role("region", name=adjustment_title).count()


def check_full(page, runs):
    page.set_viewport_size(dict(width=320, height=740))
    view = pairs(page, "Full family", *runs)
    expect(view).to_contain_text("Original probabilities changed for 1000 tests.")
    assert table(view, "Changed marginal intervals") == [["question1000", "-1 to 1", "-1 to 2"]]
    expect(view).to_contain_text("Supplied 95% intervals are marginal.")
    rows = table(view, adjustment_title)
    assert len(rows) == 12
    more = view.get_by_text("Remaining 988 changes", exact=True)
    more.press("Enter")
    rows.extend(table(view, "Other changed probabilities"))
    assert rows == [["question" + str(i), "0.125", "0.25", "0.125", "0.25"] for i in range(1, 1001)]
    narrow(page)
    more.press("Enter")
    print("Checked 1000 adjusted probabilities and one changed marginal interval", flush=True)


def altered(page, c, example):
    left, right = example
    comparison = c.get("/runs/" + left["id"] + "/compare?with=" + right["id"])
    # Use JSON just like the REST client. Sending a dictionary through
    # the test driver drops the literal "__proto__" group label.
    return page.evaluate(
        """data=>{
      const d=JSON.parse(data);
      if(d.before.groups&&!Object.hasOwn(d.before.groups,"__proto__"))throw Error("Missing source group");
      if(!summaryComparison(d))throw Error("Original comparison failed");
      const faults=[
        v=>v.recipes[0].method="different",v=>v.methods.reverse().pop(),v=>v.counts[1].used--,
        v=>v.differences.push("other"),v=>v.differences.push("nulls"),v=>v.differences.push("parser"),
        v=>v.differences.push("transform"),v=>v.differences.push("method"),
        v=>v.differences.push("sourceIdentity"),v=>v.differences.push("environment"),
        v=>v.schemas[1].columns.pop(),v=>v.reviewKeys=true,v=>v.reviewSampling=true,
        v=>v.reviewSpread=true,v=>v.reviewAnnotations=true,v=>v.reviewFilter=true,v=>v.reviewUnits=true,v=>v.reviewLevels=true
      ];
      if(d.before.groups){
        faults.push(v=>v.after.spreadUnit="m",v=>v.before.ddof=0,
          v=>v.recipes[0].response="z",v=>v.recipes[1].quantiles=[0.2],v=>v.after.varianceUnit="m",
          v=>v.after.groups["__proto__"].n++,v=>v.after.groups["__proto__"].sd=5,
          v=>v.after.groups["__proto__"].outside=2,v=>v.after.groups["__proto__"].min=8,
          v=>v.before.groups["__proto__"].relative={},v=>v.after.groups["__proto__"].variance=0,
          v=>v.before.groups["__proto__"].iqr=-1,v=>v.after.groups["__proto__"].lowerFence=null);
      }else{
        faults.push(v=>v.before.ids.reverse(),v=>v.recipes[1].hypotheses.reverse(),
          v=>v.before.size++,v=>v.after.raw[0]=0,v=>v.before.criterion="other",v=>v.after.family="other",
          v=>v.recipes[0].dependence="positive",v=>v.before.adjusted[0]=1,
          v=>v.after.logAdjusted.pop(),v=>v.before.logAdjusted[0]=null,v=>v.after.logAdjusted[1]=-750,
          v=>v.after.tail="different",v=>v.counts[1].selected--,v=>v.after.marginal={});
      }
      for(const fault of faults){
        const bad=structuredClone(d);
        fault(bad);
        if(summaryComparison(bad))throw Error("Altered comparison accepted "+fault.toString());
      }
      return faults.length;
    }""",
        json.dumps(comparison, allow_nan=False),
    )


def inspect(browser, root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        descriptions, subset, divisor, moments = ex.temperatures(c)
        near = ex.nearby(c)
        bh, holm, swapped = ex.hypotheses(c)
        print("Verified saved figures for three example studies", flush=True)
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        page.set_default_timeout(12000)
        for width, reverse in ((320, 1), (1180, -1)):
            page.set_viewport_size(dict(width=width, height=810))
            page.emulate_media(color_scheme="dark" if width == 320 else "light")
            temperatures(page, descriptions, reverse)
            origin(page, near, reverse)
            adjustments(page, bh, holm, swapped, reverse)
            print("Checked temperatures, working origins and hypothesis order at", width, flush=True)
        limit_checks(page, descriptions, subset, divisor, moments)
        check_full(page, ex.full_family(c))
        checks = sum(altered(page, c, pair) for pair in (descriptions, bh))
        assert checks == 63
        print(checks, "altered comparisons refused", flush=True)
        assert not errors, errors
        assert all(m == "GET" for m, path in seen if path.endswith(("/jobs", "/replays", "/exports")))
        page.close()
        a, b = bh
        path = "/runs/" + a["id"] + "/compare?with=" + b["id"]
        grant = c.post(
            "/clients", dict(grants=["run:read"], datasets=[a["dataset"]], expires=int(time.time()) + 120)
        )
        Client(c.host, bearer=grant["token"]).get(path, expected=403)
        Client(c.host).get(path, expected=401)
        c.post("/datasets/" + a["dataset"] + "/revoke")
        c.get(path, expected=404)
        print(
            "Missing groups, divisor change, moments, restricted client, anonymous and revoked access checked"
        )


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-comparisons-") as tmp,
        sync_playwright() as p,
    ):
        browser = p.chromium.launch(
            channel="chrome", args=["--disable-background-networking", "--disable-component-update"]
        )
        try:
            inspect(browser, Path(tmp) / "library")
        finally:
            browser.close()
