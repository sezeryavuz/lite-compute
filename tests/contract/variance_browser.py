"""Show uncertainty for compatible choices only. Compare the two stored runs offline."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path

from client import Client, service
from comparisons import welch
from domain import close, method_id, references
from playwright.sync_api import expect, sync_playwright
from regression_scale import compare_fit, read, spec, upload
from replay_browser import enter, local, narrow
from transform import assay, assay_schema, clean


def table(box, name):
    target = box.get_by_role("region", name=name, exact=True)
    expect(target).to_be_visible()
    assert target.evaluate("e=>e.scrollWidth <= e.clientWidth+1")
    return target.locator("tbody tr").evaluate_all("rs=>rs.map(r=>Array.from(r.cells,c=>c.textContent))")


def pairs(page, data, before, after):
    enter(page, "Library")
    enter(page, data)
    action = "Inspect " + after["id"][:8]
    # Seven saved runs put the earliest case on the next history page.
    expect(page.locator("#run0")).to_be_visible()
    if not page.get_by_role("button", name=action, exact=True).count():
        page.locator("#runsNext").press("Enter")
    enter(page, action)
    enter(page, "Compare runs")
    page.locator("#reference").select_option(before["id"])
    enter(page, "Compare with current")
    output = page.locator("#difference")
    expect(output.get_by_role("heading", name="What changed?", exact=True)).to_be_visible()
    narrow(page)
    return output


def fields(row):
    return list(map(float, row))


def group_checks(page, left, right):
    display = pairs(page, "Comparing group assumptions", left, right)
    expect(display).to_contain_text("B minus A")
    expect(display).to_contain_text("common population variance")
    values = table(display, "Uncertainty for one contrast")
    refs = [references[run["recipe"]["method"].split("@")[0]] for run in (left, right)]
    assert values[0][0] == "Standard error · mg/L"
    assert values[1][0] == "Degrees of freedom"
    assert values[2][0] == "95% interval · mg/L"
    assert values[3][0] == "Two-sided p"
    for i, r in enumerate(refs, 1):
        close(
            [
                float(values[0][i]),
                float(values[1][i]),
                *fields(values[2][i].split(" to ")),
                float(values[3][i]),
            ],
            [r[2], r[1], *r[4:], r[3]],
        )


def model_checks(page, left, right):
    detail = pairs(page, "Unit change", left, right)
    expect(detail).to_contain_text("same fitted coefficients")
    expect(detail).to_contain_text("asymptotic normal")
    expect(detail).to_contain_text("clusters")
    terms = table(detail, "Uncertainty for one model")
    assert [r[:2] for r in terms] == [["Intercept", "m"], ["x", "m/s"]]
    for j, (name, unit, estimate, se1, se2) in enumerate(terms, 1):
        close(float(estimate), j + 1)
        for run, se in zip((left, right), (se1, se2), strict=True):
            ref = read()[run["recipe"]["method"].split("@")[0] + str(j)]
            close(float(se), ref[1])
    detail.get_by_text("Both sets of marginal intervals", exact=True).press("Enter")
    limits = table(detail, "Marginal intervals by variance choice")
    for j, (term, unit, first, second) in enumerate(limits, 1):
        assert [term, unit] == terms[j - 1][:2]
        for run, interval in zip((left, right), (first, second), strict=True):
            ref = read()[run["recipe"]["method"].split("@")[0] + str(j)]
            close(fields(interval.split(" to ")), ref[4:])
    narrow(page)


def refuse(page, c, left, right):
    diff = c.get("/runs/" + left["id"] + "/compare?with=" + right["id"])
    rejected = page.evaluate(
        """d=>{
        if(!varianceEvidence(d))throw Error("Valid comparison rejected")
        const faults=[
          e=>e.versions[1]+="x", e=>e.counts[0].used--, e=>e.recipes[0].family="new",
          e=>e.recipes[0].method="old", e=>e.methods.reverse(),
          e=>e.after.unit="unknown", e=>e.differences.push("environment"),
          e=>e.differences.push("used"), e=>e.differences.push("formula"),
          e=>e.differences.push("diagnostics"), e=>e.reviewLevels=true,
          e=>e.reviewSampling=true, e=>e.reviewFilter=true, e=>e.reviewKeys=true, e=>e.reviewSpread=true,
          e=>e.reviewUnits=true,e=>e.reviewAnnotations=true,e=>e.differences.push("future"),
          e=>e.recipes[1].exploratory=true, e=>e.differences.push("categories"),
          e=>e.schemas[0].columns.pop(), e=>e.versions.push("extra"),
          e=>e.after.alternative="less", e=>e.before.null="other"
        ]
        if(d.after.coefficients){
          faults.push(e=>e.after.coefficients.reverse(), e=>e.after.coefficients[0].estimate++,
            e=>e.before.coefficients[1].unit="m",e=>e.after.covariance="classical",
            e=>e.before.coefficients[1].se=null,e=>e.after.coefficients[1].interval=null,
            e=>e.after.coefficients[1].interval="no",e=>e.after.residualDf--)
        }else{
          faults.push(e=>e.after.direction="reversed", e=>e.before.estimate++,
            e=>e.recipes[1].commonVariance=false,e=>e.after.groups.B.n++,e=>e.after.se=null)
        }
        for(const change of faults){
          const bad=structuredClone(d)
          change(bad)
          if(varianceEvidence(bad)) throw Error("Unsafe juxtaposition "+change.toString())
        }
        return faults.length
    }""",
        diff,
    )
    assert rejected == (32 if "coefficients" in diff["after"] else 29)
    return rejected


def exercise(browser, root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        v = upload(c, 0, 0, "noise")
        fits = []
        for kind in ("linear", "hc3"):
            r = c.fit(v, spec(kind))
            compare_fit(r["result"], kind, 0, 0, "noise", read())
            fits.append(r)
        subset = c.fit(v, dict(spec("hc3"), where=[dict(column="id", op="ne", value="1")]))
        source = c.upload(c.dataset("Comparing group assumptions"), assay, assay_schema())
        w = c.transform(source, clean)
        contrast = [
            c.fit(w, recipe)
            for recipe in (welch, dict(welch, method=method_id("student"), commonVariance=True))
        ]
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        for width, direction in ((320, 1), (1180, -1)):
            page.set_viewport_size(dict(width=width, height=820))
            page.emulate_media(color_scheme="dark" if width == 320 else "light")
            model_checks(page, *fits[::direction])
            group_checks(page, *contrast[::direction])
        warning = pairs(page, "Unit change", fits[0], subset)
        expect(warning).to_contain_text("Review the two estimates separately")
        assert not warning.get_by_role("region", name="Uncertainty for one model").count()
        rejected = sum(refuse(page, c, *pair) for pair in (fits, contrast))
        assert rejected == 61
        assert not errors
        assert all(
            method == "GET" for method, path in seen if path.endswith(("/jobs", "/exports", "/replays"))
        )
        page.close()
        print("Two pairs in both orders, changed selection and", rejected, "altered comparisons checked")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-variance-") as d, sync_playwright() as p:
        browser = p.chromium.launch(
            channel="chrome", args=["--disable-background-networking", "--disable-component-update"]
        )
        try:
            exercise(browser, Path(d) / "library")
        finally:
            browser.close()
