"""A rounded table must not hide distinct readings, correlations or test probabilities."""

# SPDX-License-Identifier: Apache-2.0
import math
import tempfile
from pathlib import Path

from affine_limits import series as orthogonal
from centres import CONTRAST
from client import Client, service
from domain import close, col, independent, method_id, references, source
from nearly_affine import REQUEST, series
from order_cases import samples
from playwright.sync_api import sync_playwright
from replay_browser import local, narrow
from secondary import secondary
from unit_scale import column, floating, groups


def exercise(browser, root):
    errors = []
    missed = []
    with service(root) as (host, code, _):
        c = Client(host, code)
        page = local(browser, c, errors, [])
        page.locator("#dataset0, #datasets, #owner, main button").first.wait_for()

        def render(v, method, *, capture=None, **opts):
            req = dict(method=method_id(method), floatReview=True, **opts)
            run = c.fit(v, req)
            if capture is not None:
                capture.extend(run["result"]["diagnostics"])
            page.evaluate(
                """r=>{
                const box=document.createElement("section");
                box.className="panel";
                box.innerHTML=estimateView(r.result.estimates,r.recipe,r.result.diagnostics||[]);
                document.querySelector("main").replaceChildren(box);
                for(const shape of box.querySelectorAll("svg *")){
                    for(const a of shape.attributes){
                        if(/NaN|Infinity|undefined/.test(a.value)) throw new Error("Invalid chart");
                    }
                }
            }""",
                run,
            )
            narrow(page)
            return run["result"]["estimates"], page.locator("main").inner_text()

        def require(name, ok):
            print(name, "passed" if ok else "missing", flush=True)
            if not ok:
                missed.append(name)

        datum = 2**52
        v = source(c, [(datum + i,) for i in range(4)], [col("y", "int64", unit="m")])
        est, text = render(v, "describe", response="y")
        assert est["groups"]["all"]["relative"]["median"] == 1.5
        require("absolute endpoints", str(datum) in text and str(datum + 3) in text)
        require(
            "positions from origin",
            "Working origin" in text and "0.75" in text and "1.5" in text and "2.25" in text,
        )
        geom = page.locator("main svg[aria-label='Box and observed dots'] rect").evaluate(
            "r=>[r.x.baseVal.value,r.width.baseVal.value]"
        )
        # Plot length 420, origin x=20. Q1=0.75 and Q3=2.25 relative to datum.
        print("Quartile box x and width", geom, flush=True)
        require("quartile geometry", geom == [125, 210])

        boundary = samples["boundary_positive1"]
        v = source(c, [(x,) for x in boundary["source"]], [col("y", "int64", unit="m")])
        est, text = render(v, "describe", response="y")
        g = est["groups"]["all"]
        assert g["relative"] == dict(
            origin=datum,
            q1=-0.25,
            median=0,
            q3=0.25,
            quantiles=[-0.25, 0, 0.25],
            lowerFence=-1,
            upperFence=1,
        )
        assert g["outside"] == 2 and g["mad"] == g["iqr"] == 0.5
        require(
            "exact fence neighbours",
            "unrounded values" in text
            and "exactly on a fence" in text
            and "-0.25" in text
            and page.locator('main circle[r="6"]').count() == 2
            and page.locator('main circle[r="4"]').count() == 6,
        )

        v = groups(c, 1)
        est, text = render(v, "student", commonVariance=True, **CONTRAST)
        require("pooled d", "Pooled standardized difference d" in text and "0.7348469" in text)
        require("support and shape", all(k in text for k in ("Minimum", "Maximum", "Skewness")))
        est, text = render(
            v,
            "paired",
            **dict(CONTRAST, design=dict(independent, kind="paired", visit="g", unitKey="pair")),
        )
        require("paired dz", "Paired standardized difference dz" in text and "1.161895" in text)
        require("interval scale", "original units" in text)

        for power, sign in [(25, 1), (25, -1), (30, 1)]:
            est, text = render(series(c, power, sign), "pearson", **REQUEST)
            pair = est["pairs"][0]
            if power == 25:
                assert abs(pair["estimate"]) < 1
                require("near correlation " + str(sign), str(pair["estimate"]) in text)
                require(
                    "interval " + str(sign), all(str(v) in text for v in pair["interval"] if abs(v) != 1)
                )
            else:
                assert pair["roundedToBoundary"]
                require("boundary note", "Rounded to 1" in text)
        probabilities = [math.nextafter(0.05, 0), 0.05, math.nextafter(0.05, 1)]
        v = floating(c, [column("p")], [(x,) for x in probabilities])
        est, text = render(
            v,
            "holm",
            columns=["p"],
            inputKind="ordinary",
            family="Three tests",
            hypotheses=["left", "middle", "right"],
        )
        assert probabilities == est["raw"]
        require("adjacent probabilities", all(str(v) in text for v in probabilities + est["adjusted"]))
        # Two distinct log tails round to the same seven significant digits.
        records = []
        v = floating(c, [column("x")], [(40,), (40.0000001,)])
        _, text = render(
            v,
            "distribution",
            capture=records,
            response="x",
            distribution="norm",
            operation="survival",
            parameters=dict(location=0, scale=1),
        )
        a, b = (d["logValue"] for d in records)
        close(a, secondary["tailNormal"][0], 1e-6)
        assert all(d["value"] is None for d in records)
        # The normal hazard at x > 0 lies between x and x + 1/x.
        gap = 40.0000001 - 40
        assert 40 * gap < a - b < (40.0000001 + 1 / 40) * gap
        require("two distinct log tails", str(a) in text and str(b) in text)

        est, text = render(orthogonal(c, 1074, 2, 1), "pearson", **REQUEST)
        pair = est["pairs"][0]
        assert pair["p"] is None and pair["statistic"] is None
        ref = references["rightAngle2"][references["rightAnglePowers"].index(1074)]
        close(pair["logP"], ref, 1e-6)
        require("log probability", str(pair["logP"]) in text)
        require("log test statistic", str(pair["logAbsStatistic"]) in text)
        assert not errors, errors
        assert not missed, missed


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-precision-") as d, sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            exercise(browser, Path(d) / "library")
        finally:
            browser.close()
