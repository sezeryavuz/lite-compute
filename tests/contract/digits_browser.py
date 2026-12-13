"""A rounded table must not hide distinct readings, correlations or test probabilities."""

# SPDX-License-Identifier: Apache-2.0
import math
import tempfile
from pathlib import Path

from centres import CONTRAST
from client import Client, service
from domain import col, independent, method_id, source
from nearly_affine import REQUEST, series
from playwright.sync_api import sync_playwright
from replay_browser import local, narrow
from unit_scale import column, floating, groups


def exercise(browser, root):
    errors = []
    missed = []
    with service(root) as (host, code, _):
        c = Client(host, code)
        page = local(browser, c, errors, [])
        page.locator("#dataset0, #datasets, #owner, main button").first.wait_for()

        def render(v, method, **opts):
            req = dict(method=method_id(method), floatReview=True, **opts)
            run = c.fit(v, req)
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
        assert not errors, errors
        assert not missed, missed


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-precision-") as d, sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            exercise(browser, Path(d) / "library")
        finally:
            browser.close()
