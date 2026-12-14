# SPDX-License-Identifier: Apache-2.0
"""Use live synthetic REST results to test the embedded presentation functions."""

import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from affine_limits import series as almost_linear
from client import Client, service
from domain import col, independent, method_id, source
from motion import raw, schema
from playwright.sync_api import sync_playwright


def estimate_changes(c, page):
    dataset = c.dataset("Rounded mean")
    heading = "<em>reading</em>"
    columns = [col("id", "id"), dict(col("y", "int64", unit="m"), name=heading)]
    spec = dict(
        method=method_id("one"),
        response="y",
        null="0",
        nullUnit="m",
        design=independent,
        floatReview=True,
    )

    def measurement(lo, hi):
        # Four observations. The mean changes by exactly 1/4 or stays fixed.
        data = f"id,{heading}\na,{lo}\nb,1000007\nc,1000008\nd,{hi}\n".encode()
        return c.fit(c.upload(dataset, data, dict(format="csv", columns=columns)), spec)

    base = measurement(1000006, 1000011)
    for first, expected in (
        (1000006, "Estimate changed from 1000008 to 1000008.25 m"),
        (1000005, "Estimate stayed at 1000008 m"),
    ):
        second = measurement(first, 1000012)
        comparison = c.get("/runs/" + base["id"] + "/compare?with=" + second["id"])
        page.evaluate(
            "diff=>{document.querySelector('main').innerHTML=explainDifference(diff)}", comparison
        )
        assert page.locator("main em").count() == 0
        text = page.locator("main").inner_text()
        assert heading + " (m)" in text and expected in text, text
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def exercise(chrome, root):
    with service(root / "library") as (host, code, _):
        page = chrome.new_page(viewport={"width": 320, "height": 800})
        page.route(
            "**/*",
            lambda route: (
                route.continue_() if urlsplit(route.request.url).netloc == host else route.abort()
            ),
        )
        page.goto("http://" + host + "/")
        c = Client(host, code)
        estimate_changes(c, page)
        seen = set()

        def check(v, k, expected, **options):
            method = method_id(k)
            recipe = dict(method=method, **options)
            if k != "summary":
                recipe["floatReview"] = True
            run = c.fit(v, recipe)
            assert run["recipe"] == recipe
            text = page.evaluate(
                """run=>{
                  const r=run.result;
                  const box=document.createElement("section");
                  box.className="panel";
                  box.innerHTML=estimateView(r.estimates,run.recipe,r.diagnostics||[]);
                  if(box.querySelector("em,script,img,a,iframe,[onclick]"))throw Error("Unhandled text");
                  document.querySelector("main").replaceChildren(box);
                  if(document.documentElement.scrollWidth>innerWidth)throw Error("Overflow");
                  if(box.querySelector("svg:not([aria-label])"))throw Error("Unlabelled chart");
                  if(box.innerHTML.includes("NaN"))throw Error("Invalid numeric display");
                  return box.innerText;
                }""",
                run,
            )
            assert expected in text and "undefined" not in text, k
            if k in ("mann_whitney", "signed_rank", "kruskal", "yuen"):
                assert "Empirical distributions" in text
                assert page.locator("svg[aria-label^='Empirical distribution']").count() > 0
                page.locator("summary", has_text="Distribution table").first.press("Enter")
                assert "Cumulative count" in page.locator("main").inner_text()
                assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if k in ("holm", "bh"):
                assert "No marginal intervals supplied" in text
            seen.add(method)

        temperatures = source(
            c,
            [(i, i, 40 + i + (1 if i % 2 else -1)) for i in range(6)],
            [col("id", "id"), col("elapsed", "int64", unit="s"), col("temperature", "int64", unit="°C")],
        )
        check(
            temperatures,
            "one",
            "Mean difference from 40 °C",
            response="temperature",
            null="40",
            nullUnit="°C",
            design=independent,
        )
        assert "2.5 deltaC" in page.locator("main").inner_text()
        check(
            temperatures,
            "linear",
            "deltaC/s",
            response="temperature",
            predictors=["elapsed"],
            design=independent,
        )
        assert "deltaC²" in page.locator("main").inner_text()
        motion = c.upload(c.dataset("Pairs"), raw, schema)
        check(motion, "summary", "Exact summary", y="c2", missing="available_cases")
        cols = [
            col("id", "id"),
            col("g", "text"),
            col("x", "int64", unit="1"),
            col("y", "int64", unit="1"),
            col("event", "text"),
        ]
        values = [
            (i, "A" if i < 12 else "B", i, i + i % 5 + int(i > 12), "yes" if i % 2 else "no")
            for i in range(24)
        ]
        v = source(c, values, cols)
        check(v, "profile", "24 distinct units", columns=["x", "y"], design=independent)
        check(v, "profile", "Missing values by group", columns=["x", "y"], group="g", design=independent)
        check(v, "frequency", "Total fraction", response="event", group="g")
        counts = source(
            c,
            [("one", "yes"), ("", "yes")],
            [col("day", "text", nulls=[""]), col("v", "category", levels=["yes", "no"], reference="no")],
        )
        check(counts, "frequency", "No denominator", response="v", group="day", missing="available_cases")
        check(counts, "profile", "No group label", columns=["v"], group="day")
        check(v, "wilson", "Wilson score", response="event", event="yes", design=independent)
        check(v, "describe", "Raw MAD", response="y", group="g")
        check(v, "moments", "sample divisor", response="y", group="g", ddof=1)
        for method, label in [
            ("covariance", "Sample covariance"),
            ("spearman", "Paired average ranks"),
            ("pearson", "Fisher z"),
        ]:
            infer = method == "pearson"
            check(
                v,
                method,
                label,
                columns=["x", "y"],
                inference=infer,
                design=dict(independent, bivariateNormal=infer),
            )
        check(
            almost_linear(c, 2097, 2, 1),
            "pearson",
            "Log |t|",
            columns=["x", "y"],
            inference=True,
            design=dict(independent, bivariateNormal=True),
        )
        edge = page.locator("main").inner_text()
        assert "imperfect association" in edge and "exceeds binary64 range" in edge
        assert "Both endpoints round" in edge and "log p =" in edge and "Infinity" not in edge
        check(v, "norm", "Euclidean", x="x")
        check(v, "dot", "same row", x="x", y="y")
        check(
            v,
            "distribution",
            "Log value",
            response="y",
            distribution="norm",
            operation="survival",
            parameters=dict(location=0, scale=2),
        )
        two = dict(response="y", group="g", design=independent)
        contrast = dict(two, contrast=["B", "A"])
        check(v, "one", "Mean difference", response="y", null="7", nullUnit="1", design=independent)
        check(v, "welch", "B minus A", **contrast)
        check(v, "student", "Standard error", **contrast, commonVariance=True)
        check(v, "yuen", "Effective n", **contrast)
        check(v, "mann_whitney", "Estimated probability", **contrast)
        check(v, "anova", "Numerator df", **two, commonVariance=True)
        check(v, "welch_anova", "Denominator df", **two)
        check(v, "chi_square", "Cramér", response="event", group="g", design=independent)
        check(
            v, "fisher", "odds ratio", **dict(contrast, response="event", event="yes", fixedMargins=True)
        )
        for method, label in [("hc3", "asymptotic"), ("linear", "Student t")]:
            check(v, method, label, response="y", predictors=["x"], design=independent)
        v = source(c, [(i % 12, *row[1:]) for i, row in enumerate(values)], cols)
        contrast["design"] = dict(independent, kind="paired", visit="g")
        check(v, "paired", "paired difference", **contrast)
        check(v, "signed_rank", "rank-biserial", **contrast, precision=0, symmetry=True)
        v = source(c, [(i, "ABC"[i % 3], *row[2:]) for i, row in enumerate(values)], cols)
        check(v, "kruskal", "Tie correction", **two)
        v = source(c, [("0.01",), ("0.2",)], [col("p", "decimal", scale=2, unit="1")])
        for method in ["holm", "bh"]:
            check(
                v,
                method,
                "test<em>one</em>",
                columns=["p"],
                family="planned",
                hypotheses=["test<em>one</em>", "other"],
                dependence="independent",
            )
        catalogue = c.get("/methods?limit=200")["items"]
        available = {m["id"] for m in catalogue if m["available"]}
        retirements = {old: method["id"] for method in catalogue for old in method["retired"]}
        # Verify each mapping independently, including all five superseded
        # distribution versions. A count alone cannot detect a substitution.
        revisions = {
            5: "distribution",
            4: "pearson linear hc3",
            3: "anova welch_anova one",
            2: "describe covariance paired welch student yuen",
            1: "bh profile dot mann_whitney signed_rank kruskal spearman fisher",
        }
        expected = {
            f"{key}@1.0.{n}": f"{key}@1.0.{last}"
            for last, names in revisions.items()
            for key in names.split()
            for n in range(last)
        }
        assert sum(len(m["retired"]) for m in catalogue) == len(expected) == 46
        assert retirements == expected, expected.items() ^ retirements.items()
        # No substitution during rendering. The current version is an explicit choice.
        assert page.evaluate(
            "items=>items.map(id=>retiredMethod(id)?.replacement)", list(retirements)
        ) == list(retirements.values())
        assert page.evaluate("ids=>ids.every(id=>retiredMethod(id)===null)", list(available))
        assert available - seen == {"ols1@1.0.0"} and seen <= available
        page.close()
        print(len(seen), "result renderers with real synthetic data, escaped labels and narrow tables")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-cards-") as tmp, sync_playwright() as pw:
        chrome = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            exercise(chrome, Path(tmp))
        finally:
            chrome.close()
