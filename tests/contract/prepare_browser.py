# SPDX-License-Identifier: Apache-2.0
"""Compose a preparation using only labelled inputs and verify its ordered parents."""

import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, rights, service
from domain import col, source
from playwright.sync_api import expect, sync_playwright


def journey(browser, root):
    with service(root / "library") as (host, code, _):
        c = Client(host, code)
        other = source(
            c,
            [("001", "alpha"), ("003", "beta")],
            [col("subject", "id"), col("site", "text")],
            "Key lookup",
            dict(rights, results=False, rows=False, originals=False),
        )
        source(
            c,
            [("001", "bad"), ("001", "duplicate")],
            [col("subject", "id"), col("site", "text")],
            "Duplicate lookup",
        )
        v = source(
            c,
            [("001", 10, 4), ("002", 12, 8), ("003", 15, 9)],
            [col("subject", "id"), col("x", "int64", unit="cm"), col("y", "int64", unit="cm")],
            "Lengths",
        )
        page = browser.new_page(viewport={"width": 320, "height": 720})
        page.set_default_timeout(20000)
        errors, commits = [], []

        def local(route):
            req = route.request
            if urlsplit(req.url).netloc != host:
                errors.append("unexpected origin")
                return route.abort()
            if req.method == "POST" and req.url.endswith("/transforms"):
                commits.append(req.post_data_json)
            return route.continue_()

        page.route("**/*", local)
        page.on("pageerror", lambda err: errors.append(err.name))
        url = "http://" + host
        page.context.add_cookies(
            [
                dict(
                    name="lc_session",
                    value=c.headers["Cookie"].split("=", 1)[1],
                    url=url,
                    httpOnly=True,
                    sameSite="Strict",
                )
            ]
        )
        page.goto(url + "/")

        def el(name):
            return page.locator("#" + name)

        def select(name, value):
            el(name).select_option(value)

        def press(name):
            button = el(name)
            expect(button).to_be_enabled(timeout=20000)
            button.focus()
            page.keyboard.press("Enter")

        def fit():
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            assert el("editSteps").get_attribute("open") is None

        def preview(extend=True):
            fit()
            press("reviewSteps")
            expect(el("derive")).to_be_visible(timeout=20000)
            fit()
            if extend:
                press("extend")

        def join(name):
            el("findTitle").fill(name)
            press("findRight")
            press("listVersions")
            press("useRight")
            select("pair0key0", "subject")
            select("pair0key1", "subject")

        press("dataset0")
        press("v0")
        press("transform")
        for op in ["sort", "rename", "project", "cast", "group", "long", "wide", "recode", "filter"]:
            select("newOp", op)
            fit()
        select("newOp", "derive")
        el("stepid").fill("magnitude")
        el("stepname").fill("Magnitude")
        for depth in range(7):
            select("node" + str(depth) + "Op", "abs")
        select("node7Column", "x")
        expect(el("node7Op").locator('option[value="abs"]')).to_have_count(0)
        with page.expect_request(lambda r: r.url.endswith("/transforms/preview")) as sent:
            preview(False)
        flat = sent.value.post_data_json["steps"][0]["expr"]["prefix"]
        assert flat == [dict(op="abs")] * 7 + [dict(column="x")]
        expect(el("changes")).to_contain_text("Magnitude (cm)")
        expect(el("changes")).to_contain_text("used 24 scalar evaluations")
        expect(el("changes")).to_contain_text("512 MiB")
        select("newOp", "group")
        select("summary0Fn", "quantile")
        select("summary0Value", "x")
        el("summary0Probability").fill("0.25")
        el("summary0Id").fill("quartile")
        press("addSummary")
        select("summary1Fn", "variance")
        select("summary1Value", "x")
        select("summary1Divisor", "0")
        el("summary1Id").fill("whole")
        el("stepFloat").check()
        preview(False)
        expect(el("changes")).to_contain_text("Review the grouped measures")
        expect(el("changes")).to_contain_text("quartile (cm)")
        expect(el("changes")).to_contain_text("whole (cm^2)")
        expect(el("changes")).to_contain_text("11")
        select("newOp", "derive")
        el("stepid").fill("delta")
        el("stepname").fill("Difference")
        select("node0Op", "sub")
        select("node1Column", "x")
        select("node2Column", "y")
        preview(False)
        expect(el("changes")).to_contain_text("Difference (cm)")
        el("stepname").fill("Signed difference")
        expect(el("derive")).to_have_count(0)
        preview()
        select("newOp", "convert")
        select("stepcolumn", "delta")
        select("stepto", "m")
        el("stepScale").fill("2")
        preview()
        select("newOp", "join")
        join("Duplicate lookup")
        press("reviewSteps")
        expect(el("alert")).to_contain_text("DUPLICATE_KEY")
        assert not commits
        press("otherTable")
        join("Key lookup")
        preview(False)
        expect(el("changes")).to_contain_text("Unmatched left rows · 1")
        expect(el("changes")).to_contain_text("alpha")
        expect(el("changes")).to_contain_text("0.06")
        press("derive")
        expect(el("population")).to_contain_text("Signed difference (m)")
        page.get_by_text("Explore records and sources", exact=True).click()
        expect(el("recordHeading")).to_contain_text("1–3 of 3")
        expect(el("observationWindow")).to_contain_text("Lookup 2")
        el("stepRecords > summary").press("Enter")
        expect(el("stepSetPage")).to_contain_text("1–3 of 3 matching records")

        for change in [
            lambda view: view.update(step=2),
            lambda view: view.update(kind="changed"),
            lambda view: view.update(total=15),
            lambda view: view.update(items=[1]),
            lambda view: view.update(count=0, items=[]),
        ]:

            def substitute(route):
                assert urlsplit(route.request.url).netloc == host
                response = route.fetch(max_redirects=0)
                assert response.status == 200
                view = response.json()
                assert view["step"] == 3 and view["kind"] == "unmatched"
                change(view)
                route.fulfill(json=view)

            page.route("**/changes?step=3&kind=unmatched&offset=0&limit=20", substitute, times=1)
            select("stepKind", "3-unmatched")
            expect(el("stepRows").get_by_role("alert")).to_contain_text("does not match")
            expect(el("stepSetNumber")).to_have_count(0)
            select("stepKind", "1-changed")
            expect(el("stepSetPage")).to_contain_text("1–3 of 3 matching records")
        print("Five substituted preparation pages rejected before source inspection")
        select("stepKind", "3-unmatched")
        expect(el("stepRows")).to_contain_text("Record numbers · 2")
        assert not el("stepSetVisit").count()
        expect(el("stepBasis")).to_contain_text("intermediate")
        select("stepKind", "3-rightUnmatched")
        expect(el("stepSetPage")).to_contain_text("No matching records")
        select("stepKind", "1-changed")
        expect(el("stepSetPage")).to_contain_text("1–3 of 3")
        select("stepSetNumber", "2")
        press("stepSetVisit")
        expect(el("recordHeading")).to_contain_text(v["id"][:8] + " · 2–3 of 3")
        press("backRecord")
        expect(el("recordHeading")).to_contain_text("1–3 of 3")
        el("byField > summary").press("Enter")
        expect(el("fieldRecord")).to_have_value("1")
        select("traceChoice", "2")
        expect(el("fieldRecord")).to_have_value("2")
        expect(el("fieldPage")).to_contain_text("Record 2 · Input 2")
        expect(el("fieldRows")).to_contain_text("structural (absent)")
        select("fieldRecord", "3")
        expect(el("traceChoice")).to_have_value("3")
        expect(el("fieldPage")).to_contain_text("Record 3 · Input 3 · Lookup 2")
        expect(el("fieldRows")).to_contain_text("003")
        expect(el("fieldRows")).to_contain_text("beta")
        select("followTarget", "1")
        press("followLink")
        expect(el("recordHeading")).to_contain_text(other["id"][:8] + " · 2–2 of 2")
        expect(el("observationWindow")).to_contain_text("Line 3")
        expect(el("observationWindow")).to_contain_text("beta")
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        press("backRecord")
        expect(el("recordHeading")).to_contain_text("1–3 of 3")
        expect(el("traceChoice")).to_have_value("3")
        expect(el("followTarget")).to_have_value("1")
        el("byField > summary").press("Enter")
        expect(el("fieldRecord")).to_have_value("3")
        expect(el("fieldRows")).to_contain_text("beta")
        el("recordNumber").fill("3")
        press("recordGo")
        expect(el("recordHeading")).to_contain_text("3–3 of 3")
        page.get_by_text("Explore records and sources", exact=True).click()
        assert len(commits) == 1
        body = commits[0]
        assert body["right"] == other["id"]
        assert [step["op"] for step in body["steps"]] == ["derive", "convert", "join"]
        assert body["steps"][0]["expr"] == dict(op="sub", args=[dict(column="x"), dict(column="y")])
        press("preview")
        press("run")
        press("verify")
        press("localReplay")
        expect(page.locator("main")).to_contain_text("Fresh replay · exact match", timeout=30000)
        press("export")
        press("examine")
        expect(el("alert")).to_contain_text("FORBIDDEN")
        versions = c.get("/datasets/" + v["dataset"] + "/versions")["items"]
        joined = versions[0]
        assert joined["inputs"] == [v["id"], other["id"]]
        rows = c.get("/runs?dataset=" + v["dataset"])["items"]
        assert len(rows) == 2
        c.post("/datasets/" + other["dataset"] + "/revoke")
        for row in rows:
            c.get("/runs/" + row["id"], expected=404)
            c.post("/runs/" + row["id"] + "/replays/preview", expected=404)
        c.get("/versions/" + joined["id"], expected=404)
        c.get("/versions/" + v["id"])
        assert not errors, errors
        page.close()
        print("Typed calculation, conversion, duplicate keys, multi-source replay and withdrawal passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-prep-") as tmp, sync_playwright() as pw:
        chrome = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            journey(chrome, Path(tmp))
        finally:
            chrome.close()
