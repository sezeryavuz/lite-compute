"""Navigate from the complete diagnostic overview to the original observation."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import models
import motion
from client import Client, service, sha
from overview import targets
from playwright.sync_api import expect, sync_playwright


def saved(path, exact):
    with service(path) as (host, code, _):
        c = Client(host, code)
        d = c.dataset("Synthetic fit")
        if exact:
            data, _ = targets.grouped_pairs()
            run = c.fit(c.upload(d, data, motion.schema), motion.recipe)
        else:
            data = "".join(models.factorial(delta=8)).encode()
            run = c.fit(c.upload(d, data, models.schema), models.recipe)
        return run["id"]


overview_faults = (
    "binding",
    "position",
    "malformed",
    "reduced",
    "rounded",
    "sign",
    "type",
    "ties",
    "contradiction",
    "inversion",
    "duplicate",
    "preview",
    "reorder",
    "spurious",
    "flag",
    "hidden_flag",
    "hidden_leverage",
    "hidden_limit",
    "undercount",
)
numeric_faults = ("erase_flag", "move_flag", "masked_cook", "counted_twice")


def substitute(info, case):
    peak = info["peakResidual"]
    first, last = info["blocks"][0], info["blocks"][-1]
    if case == "binding":
        info["sha256"] = "0" * 64
    elif case == "position":
        last["maximum"]["position"] += info["count"]
    elif case == "malformed":
        last["minimum"]["value"] = "-1/1/1"
    elif case == "reduced":
        first["maximum"]["value"] = "0/2"
    elif case == "rounded":
        # This exceeds 32 but collapses to 32 in binary64.
        peak["value"] = "32000000000000000001/1000000000000000000"
    elif case == "sign":
        peak["value"] = "-32/1"
    elif case == "type":
        peak["value"] = 32
    elif case == "ties":
        peak["ties"] += 1
    elif case == "contradiction":
        info["peakLeverage"]["value"] = "-1/33"
    elif case == "inversion":
        last["minimum"], last["maximum"] = last["maximum"], last["minimum"]
    elif case == "duplicate":
        last["minimum"].update(last["maximum"])
    elif case == "preview":
        first["minimum"]["value"] = "-2/1"
    elif case == "reorder":
        last["minimum"]["record"] = last["maximum"]["record"]
    elif case == "spurious":
        info.update(peakCook=dict(peak), cookRows=1)
    elif case == "flag":
        first.update(flagged=1, firstFlag=dict(position=1, record=2))
        info["flagged"] = 1
    elif case == "hidden_flag":
        last.update(flagged=1, firstFlag=dict(position=66, record=68))
        info["flagged"] = 1
    elif case in {"hidden_leverage", "hidden_limit"}:
        value = "1/12" if case == "hidden_leverage" else "2/1"
        info["peakLeverage"].update(record=68, position=66, ties=1, value=value)
    elif case == "undercount":
        info["peakLeverage"]["ties"] = 1
    elif case == "erase_flag":
        last.update(flagged=0, firstFlag=None)
        info["flagged"] = 0
    elif case == "move_flag":
        last["firstFlag"].update(position=119999, record=119999)
    elif case == "masked_cook":
        info.update(peakCook=None, cookRows=0)
    elif case == "counted_twice":
        last.update(flagged=2, firstFlag=dict(position=119999, record=119999))
        info["flagged"] = 2
    else:
        raise AssertionError(case)


def visit(browser, path, exact):
    rid = saved(path, exact)
    with service(path, False) as (host, code, _):
        page = browser.new_page(
            viewport={"width": 320 if exact else 1180, "height": 760},
            color_scheme="dark" if exact else "light",
        )
        errors, scans = [], []
        fault = ""

        def requests(route):
            url = urlsplit(route.request.url)
            if url.netloc != host or url.scheme != "http":
                errors.append("unexpected request")
                return route.abort()
            if url.path.endswith("/diagnostics") and fault:
                assert url.path == "/api/v1/runs/" + rid + "/diagnostics"
                response = route.fetch(max_redirects=0)
                assert response.status == 200
                info = response.json()
                if "pageSha256" not in info:
                    return route.fulfill(json=info)
                if fault in {"run", "version"}:
                    info[fault] = "A" * 26
                elif fault == "method":
                    info[fault] = "other@1.0.0"
                elif fault == "sha256":
                    info[fault] = "b" * 64
                elif fault in {"total", "offset"}:
                    info[fault] += 1
                elif fault == "nextOffset":
                    info[fault] = 0
                elif fault == "items":
                    info[fault].clear()
                elif fault == "residual":
                    info["items"][0][fault] = "15/1"
                elif fault == "record":
                    info["items"][0][fault] = 67
                elif fault == "preview":
                    info["items"][0]["leverage"] = "7/8"
                elif fault == "switched":
                    info["items"][0]["influential"] = True
                elif fault == "past_limit":
                    info["items"][0]["leverage"] = "1/15"
                elif fault == "under_mean":
                    info["items"][0]["leverage"] = "1/99"
                elif fault == "invented_distance":
                    info["items"][0]["cook"] = None
                if fault == "pageSha256":
                    info[fault] = "0" * 64
                else:
                    # The response checksum alone cannot establish which page was requested.
                    del info["pageSha256"]
                    encoded = json.dumps(info, sort_keys=True, separators=(",", ":")).encode("ascii")
                    info["pageSha256"] = sha(encoded)
                return route.fulfill(json=info)
            if url.path.endswith("/diagnostics/overview"):
                assert url.path == "/api/v1/runs/" + rid + "/diagnostics/overview" and not url.query
                scans.append(True)
                if fault:
                    request = route.fetch(max_redirects=0)
                    assert request.ok
                    info = request.json()
                    substitute(info, fault)
                    return route.fulfill(json=info)
            route.continue_()

        page.route("**/*", requests)
        page.on("pageerror", lambda exc: errors.append(exc.name))
        page.goto("http://" + host + "/")
        page.get_by_label("Owner code").fill(code)
        page.keyboard.press("Enter")

        def key(name):
            page.locator("#" + name).press("Enter")

        def fitted():
            return page.evaluate("""()=>{
              const frame=document.querySelector("#fitOverview");
              const chart=frame.querySelector("svg");
              if(!chart||/NaN|Infinity|undefined/.test(chart.innerHTML))return false;
              const rect=chart.querySelector("rect");
              const position=Number(rect.getAttribute("x"));
              const width=Number(rect.getAttribute("width"));
              return document.documentElement.scrollWidth<=innerWidth&&
                frame.scrollWidth<=frame.clientWidth+1&&position>=18&&position+width<=342.0001;
            }""")

        key("dataset0")
        key("run0")
        key("diagnose > summary")
        assert not scans
        faults = overview_faults if exact else numeric_faults
        for fault in faults:
            key("scanFit")
            expect(page.locator("#fitOverview [role=alert]")).to_contain_text(
                "does not match", timeout=30000
            )
            expect(page.locator("#fitOverview svg")).to_have_count(0)
        print(len(faults), "substituted overviews rejected")
        fault = ""
        key("scanFit")
        heading = page.locator("#fitSummaryHeading")
        expect(heading).to_have_text(
            "All 66 fitted rows" if exact else "All 120,000 fitted rows", timeout=30000
        )
        expect(heading).to_be_focused()
        assert len(scans) == len(faults) + 1
        chart = page.locator("#fitOverview svg[role=img]")
        expect(chart).to_have_count(1)
        expect(chart.locator("g")).to_have_count(24)
        assert fitted()
        picker = page.locator("#rangeBlock")
        expect(picker).to_have_value("1" if exact else "24")
        picker.press("Home")
        expect(picker).to_have_value("1")
        picker.press("ArrowRight")
        expect(picker).to_have_value("2")
        picker.press("End")
        expect(picker).to_have_value("24")
        summary = "64–66 · 0 flagged" if exact else "115001–120000 · 1 flagged"
        assert picker.get_attribute("aria-valuetext").endswith(summary)
        assert fitted()
        if exact:
            expect(page.locator("#fitOverview")).to_contain_text("32 m")
            expect(page.locator("#fitOverview")).to_contain_text("first of 66 tied")
            expect(page.locator("#peakDistance")).to_have_count(0)
            expect(page.locator("#jumpFlag")).to_have_count(0)
            expect(page.locator("#jumpHigh")).to_contain_text("record 68")
        else:
            expect(page.locator("#fitOverview")).to_contain_text("1 flagged for review")
            expect(page.locator(".peakRows strong").first).to_contain_text("8.9998 mV")
            for card in page.locator(".peakRows>div").all():
                if card.locator("strong").text_content().startswith("≈"):
                    expect(card.locator(".savedNumber")).to_contain_text("Stored")
            expect(page.locator("#peakDistance")).to_contain_text("record 120000")
            expect(page.locator("#jumpFlag")).to_contain_text("record 120000")
            page.set_viewport_size({"width": 320, "height": 740})
            assert fitted()
        if exact:
            for fault in (
                "run",
                "version",
                "method",
                "sha256",
                "offset",
                "total",
                "nextOffset",
                "items",
                "residual",
                "record",
                "pageSha256",
                "switched",
                "past_limit",
                "under_mean",
                "invented_distance",
            ):
                key("jumpHigh")
                area = page.locator("#diagnosticRows")
                expect(area.get_by_role("alert")).to_contain_text("does not match")
                expect(area.locator("table")).to_have_count(0)
                expect(area.locator("#inspectInput")).to_have_count(0)
            fault = ""
            # A different valid row in the 40-row preview is not the one requested.
            fault = "preview"
            key("readPage")
            expect(page.locator("#diagnosticRows [role=alert]")).to_contain_text("does not match")
            fault = ""
            key("readPage")
            expect(page.locator("#diagnosticRows")).to_contain_text("Showing 40 diagnostic rows")
            key("detailsNext")
            expect(page.locator("#diagnosticRows")).to_contain_text("Showing 26 diagnostic rows")
            expect(page.locator("#diagnosticPosition")).to_be_focused()
            expect(page.locator("#detailsNext")).to_have_count(0)
            page.locator("#detailRecord").select_option("68")
            key("detailSource")
            expect(page.locator("#recordHeading")).to_contain_text("68–68 of 68")
            key("returnToStudy")
            expect(page.locator("#detailSource")).to_be_focused()
            expect(page.locator("#detailRecord")).to_have_value("68")
            expect(page.locator("#position")).to_have_value("41")
            key("detailsBack")
            expect(page.locator("#diagnosticPosition")).to_be_focused()
            expect(page.locator("#diagnosticRows")).to_contain_text("Showing 40 diagnostic rows")
            assert fitted()
            print("Sixteen substituted diagnostic pages refused. Page and record navigation passed.")
        for name in ["peakHat"] if exact else ["peakHat", "peakDistance"]:
            key(name)
            expect(page.locator("#locatedRow")).to_be_focused()
            key("backToOverview")
            expect(page.locator("#" + name)).to_be_focused()
        target = "jumpHigh" if exact else "jumpFlag"
        key(target)
        row = page.locator("#locatedRow")
        expect(row).to_be_focused()
        expect(row).to_have_text(
            "Record 68 · diagnostic position 66"
            if exact
            else "Record 120000 · diagnostic position 120000"
        )
        expect(page.locator("#diagnosticRows")).to_contain_text("Showing 1 diagnostic row from position")
        area = page.locator("#diagnosticRows")
        if exact:
            expect(area).to_contain_text("Leverage above 4/66")
            expect(area.locator("table")).not_to_contain_text("Yes")
        else:
            expect(area).to_contain_text("Leverage above 6/120000")
            expect(area).to_contain_text("Cook’s distance above 4/120000")
            expect(area.locator("table")).to_contain_text("Yes · Cook’s distance")
        key("backToOverview")
        expect(page.locator("#" + target)).to_be_focused()
        key("peakError")
        expect(row).to_be_focused()
        key("inspectInput")
        expect(page.locator("#recordHeading")).to_be_focused(timeout=30000)
        expect(page.locator("#recordHeading")).to_contain_text(
            "68–68 of 68" if exact else "120000–120000 of 120000"
        )
        expect(page.locator("#observationWindow td").last).to_have_text("35" if exact else "18")
        key("returnToStudy")
        expect(page.locator("#inspectInput")).to_be_focused()
        expect(page.locator("#observationWindow")).to_be_empty()
        assert fitted()
        assert not errors
        page.close()
        print("Keyboard inspection reached input record", 68 if exact else 120000)


def flag_reasons(browser, root):
    from domain import close
    from edge_lines import answers

    known = answers()
    for i, (name, want) in enumerate(
        [
            ("at threshold", "No"),
            ("above threshold", "Yes · leverage"),
            ("both criteria", "Yes · leverage and Cook’s distance"),
        ]
    ):
        path = root / str(i)
        with service(path) as (host, code, _):
            c = Client(host, code)
            d = c.dataset("Six records")
            if name in known:
                sample = known[name]
                run = c.fit(c.upload(d, sample["source"].encode(), motion.schema), motion.recipe)
                assert run["result"]["diagnostics"] == sample["diagnostics"]
            else:
                data, hat, cook = targets.both_flags()
                columns = models.schema["columns"]
                version = c.upload(d, data, dict(models.schema, columns=[columns[j] for j in (0, 1, 3)]))
                run = c.fit(version, dict(models.recipe, predictors=["x"]))
                row = run["result"]["diagnostics"][-1]
                close(row["leverage"], hat)
                close(row["cook"], cook)
                assert row["influential"] is True
            overview = c.get("/runs/" + run["id"] + "/diagnostics/overview")
            assert overview["peakLeverage"]["record"] == 6
            assert overview["flagged"] == int(i != 0)
        with service(path, False) as (host, code, _):
            page = browser.new_page(viewport={"width": 320, "height": 760})
            errors = []

            def local(route):
                if urlsplit(route.request.url).netloc != host:
                    errors.append("unexpected request")
                    return route.abort()
                route.continue_()

            page.route("**/*", local)
            page.on("pageerror", lambda err: errors.append(err.name))
            page.goto("http://" + host + "/")
            page.get_by_label("Owner code").fill(code)
            page.keyboard.press("Enter")
            for key in ["dataset0", "run0", "diagnose > summary", "scanFit", "peakHat"]:
                page.locator("#" + key).press("Enter")
            expect(page.locator("#locatedRow")).to_have_text("Record 6 · diagnostic position 6")
            expect(page.locator("#diagnosticRows table").get_by_text(want, exact=True)).to_have_count(1)
            expect(page.locator("#diagnosticRows")).to_contain_text("Leverage above 4/6")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert not errors
            page.close()
            print(name, "on record 6", want)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-overview-") as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            flag_reasons(browser, Path(tmp))
            visit(browser, Path(tmp) / "motion", True)
            visit(browser, Path(tmp) / "factorial", False)
        finally:
            browser.close()
