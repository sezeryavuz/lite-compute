"""Compare saved exact fits by keyboard and verify every position against hand calculations."""

# SPDX-License-Identifier: Apache-2.0
import copy
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from motion import raw, recipe, schema
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "science"))
from fitted_changes import reference


def check(browser, root):
    with service(root / "library") as (host, code, _):
        c = Client(host, code)
        d = c.dataset("Fitted values")
        page = browser.new_page(viewport=dict(width=320, height=730), color_scheme="dark")
        site = "http://" + host
        offsite, errors = [], []

        def local(route):
            if urlsplit(route.request.url).netloc == host:
                route.continue_()
            else:
                offsite.append(True)
                route.abort()

        page.route("**/*", local)
        page.on("pageerror", lambda err: errors.append(err.name))
        page.goto(site + "/")
        # The REST client used the single-use code. Exercise the embedded view
        # logic with its returned comparisons in a separate unauthenticated tab.
        expect(page.get_by_label("Owner code")).to_be_visible()
        heading = b"time,distance\n"

        def fit(data, unit="m", **options):
            cols = [schema["columns"][0], dict(schema["columns"][1], unit=unit)]
            v = c.upload(d, data, dict(schema, columns=cols))
            return c.fit(v, dict(recipe, **options))

        def compare(first, second):
            diff = c.get("/runs/" + first["id"] + "/compare?with=" + second["id"])
            page.evaluate(
                """d=>{
                  const view=document.querySelector("main");
                  view.innerHTML=explainDifference(d);
                  attachFitComparison(view,d);
                }""",
                diff,
            )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            return page.locator("main")

        def visit(first, second, name):
            scope = compare(first, second)
            toggle = scope.get_by_role(
                "slider", name="Predictor position along the shared range for both fits"
            )
            expect(toggle).to_have_value("100")
            expect(scope.locator(".fitChange svg[role=img]")).to_have_count(1)
            toggle.press("Home")
            expect(toggle).to_have_value("0")
            toggle.press("ArrowRight")
            expect(toggle).to_have_value("1")
            toggle.press("End")
            expect(toggle).to_have_value("100")
            values = toggle.evaluate("""el=>{
                const observations=[];
                const panel=el.closest(".fitChange");
                const svg=panel.querySelector("svg");
                for(let i=0;i<=100;i++){
                  el.value=i;
                  el.dispatchEvent(new Event("input",{bubbles:true}));
                  const readout=Array.from(panel.querySelectorAll("label span,dd"),c=>c.textContent);
                  const text=el.getAttribute("aria-valuetext");
                  if(!readout.every(v=>text.includes(v)))throw Error("missing accessible comparison");
                  if(document.documentElement.scrollWidth>innerWidth)throw Error("overflow");
                  if(/NaN|Infinity|undefined/.test(svg.innerHTML))throw Error("nonfinite coordinates");
                  const marker=panel.querySelector("circle");
                  const x=Number(marker.getAttribute("cx"));
                  const y=Number(marker.getAttribute("cy"));
                  if(Math.abs(x-(18+324*i/100))>1e-7||y<18||y>142)throw Error("outside plot");
                  observations.push(readout);
                }
                return observations;
            }""")
            units = ["s", "K", "K", "deltaK"] if name == "kelvin" else ["s", "m", "m", "m"]
            assert len(values) == 101
            for position, observed in enumerate(values):
                wanted = [x + " " + u for x, u in zip(reference(name, position), units, strict=True)]
                assert observed == wanted, (name, position, observed, wanted)

        base = fit(raw)
        corrected = fit(raw.replace(b"4,8", b"4,9"))
        visit(base, corrected, "motion")
        visit(corrected, base, "reverse")
        visit(base, fit(raw.replace(b"2,4", b"2,5")), "centre")
        visit(base, fit(raw.replace(b"4,8", b"4,8.000001")), "tiny")
        high = heading + b"999999999,2\n999999999.000001,4\n999999999.000002,6\n"
        visit(fit(high, where=[]), fit(high.replace(b"1,4", b"1,5"), where=[]), "shifted")
        second = fit(heading + b"3,7\n4,9\n5,11\n")
        visit(base, second, "intersection")
        temperature = heading + b"0,273\n1,275\n2,277\n3,279\n4,281\n"
        visit(fit(temperature, "K"), fit(temperature.replace(b"281", b"282"), "K"), "kelvin")
        for last in (b"1,2\n2,4\n", b"2,4\n3,6\n"):
            scope = compare(fit(heading + b"0,0\n" + last), second)
            expect(scope.get_by_role("slider")).to_have_count(0)
            expect(scope).to_contain_text("ranges share no interval")
        for current in (base, fit(raw, "cm"), fit(raw.replace(b"6,30", b"6,31"))):
            scope = compare(base, current)
            expect(scope.get_by_role("slider")).to_have_count(0)

        def plot(run):
            page.evaluate(
                """r=>{
                  const view=document.querySelector('main');
                  view.innerHTML='<section class="panel">'+linePlot(r)+'</section>';
                  if(typeof attachPointReview==="function")attachPointReview(r);
                }""",
                run,
            )
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            return page.locator("#pointReview")

        def inspect(run, records, last, expected):
            box = plot(run)
            box.locator("summary").press("Enter", timeout=4000)
            picker = box.get_by_label("Plotted observation")
            assert picker.locator("option").all_text_contents() == [
                "Record " + str(record) for record in records
            ]
            picker.select_option(str(last))
            expect(box.get_by_role("status")).to_contain_text("Record " + str(last))
            expect(box.locator("dd")).to_have_text(expected)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert page.evaluate("""()=>{
              const svg=document.querySelector('.observedFit svg');
              if(/NaN|Infinity|undefined/.test(svg.innerHTML))return false;
              const rect=svg.getBoundingClientRect();
              const boxes=Array.from(svg.querySelectorAll("text"))
                .map(t=>t.getBoundingClientRect()).filter(b=>b.height>0);
              return boxes.every((b,i)=>b.height>=11&&b.left>=rect.left-1&&b.right<=rect.right+1&&
                b.top>=rect.top-1&&b.bottom<=rect.bottom+1&&boxes.slice(i+1).every(a=>
                  a.bottom<=b.top||a.top>=b.bottom||a.left>=b.right||a.right<=b.left));
            }""")

        inspect(base, range(1, 6), 5, ["4 s", "8 m", "8 m", "0 m"])
        inspect(corrected, range(1, 6), 5, ["4 s", "9 m", "8.6 m", "0.4 m"])
        picker = page.get_by_label("Plotted observation")
        picker.press("ArrowUp")
        expect(page.locator("#pointReview dd")).to_have_text(["3 s", "6 m", "6.4 m", "-0.4 m"])
        observed = page.locator(".observedFit [data-pair]")
        expect(observed).to_have_count(5)
        observed.first.click()
        expect(picker).to_have_value("1")
        expect(page.locator("#pointReview dd")).to_have_text(["0 s", "0 m", "-0.2 m", "0.2 m"])
        clipped = fit(heading + b"0,1\n6,3\n1,\n1,1\n1,1\n3,4\n")
        inspect(clipped, [1, 4, 5, 6], 5, ["1 s", "1 m", "28/19 m", "-9/19 m"])
        repeated = fit(heading + b"1,2\n" * 40 + b"2,4\n", where=[])
        inspect(repeated, range(1, 41), 40, ["1 s", "2 m", "2 m", "0 m"])
        expect(page.locator("main")).to_contain_text("Showing 40 of 41")
        expect(page.locator(".observedFit polyline")).to_have_count(0)
        warm = fit(temperature.replace(b"281", b"282"), "K")
        inspect(warm, range(1, 6), 5, ["4 s", "282 K", "281.6 K", "0.4 deltaK"])
        shifted = fit(high, where=[])
        inspect(shifted, range(1, 4), 2, ["999999999.000001 s", "4 m", "4 m", "0 m"])
        coords = page.locator(".observedFit [data-pair]").evaluate_all(
            "items=>items.map(e=>Number(e.getAttribute('cx')))"
        )
        assert coords[0] < coords[1] < coords[2] and abs(2 * coords[1] - coords[0] - coords[2]) < 1e-8

        for altered in (
            dict(record=1),
            dict(record=8),
            dict(fitted="7/1"),
            dict(x="1/0"),
            dict(residual="0/1"),
        ):
            damaged = copy.deepcopy(corrected)
            damaged["result"]["diagnostics"][-1].update(altered)
            expect(plot(damaged)).to_have_count(0)
            expect(page.locator("main")).to_contain_text("Check the saved diagnostics")
        print(
            "Plotted readings, signed residuals, row gaps, absolute temperatures and diagnostic limits passed"
        )
        assert not errors and not offsite
        print(
            "707 fitted comparisons, keyboard, four readings per position and five limits at 320 px passed"
        )
        page.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-fit-") as folder, sync_playwright() as p:
        chrome = p.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            check(chrome, Path(folder))
        finally:
            chrome.close()
