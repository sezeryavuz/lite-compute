# SPDX-License-Identifier: Apache-2.0
"""Compose a preparation using only labelled inputs and verify its ordered parents."""

import tempfile
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, rights, service, sha
from domain import col, source
from playwright.sync_api import expect, sync_playwright


def grouped_pages(page, c):
    group = source(
        c,
        [(f"site{i % 16:02}", i) for i in range(32)],
        [col("site", "id"), col("reading", "int64", unit="m")],
        "Site summaries",
    )
    prepared = c.transform(
        group, [dict(op="group", keys=["site"], aggregates=[dict(id="n", fn="count", column="reading")])]
    )
    assert len(prepared["table"]["sample"]) == 12 and prepared["table"]["rows"] == 16
    page.get_by_role("button", name="Library", exact=True).press("Enter")
    page.get_by_role("button", name="Site summaries", exact=True).press("Enter")
    for selector in ("#v0", "#inspectRecords>summary"):
        page.locator(selector).press("Enter")
    box = page.locator("#observationWindow")
    expect(page.locator("#recordHeading")).to_contain_text("1–8 of 16")
    expect(box).to_contain_text("2 group members")
    real = None
    group_changes = [
        dict(step=2),
        dict(first=0),
        dict(count=0),
        dict(count=21),
        dict(count=1.5),
        dict(membership="z" * 64),
        dict(keyDigest="missing"),
    ]
    row_changes = [
        dict(left=[33]),
        dict(right=[1]),
        dict(clipped=[1]),
        dict(span=[13, 13]),
        dict(offsets={"site": "Z"}),
        dict(missing=[dict(column=1, kind="blank", reason="blank")]),
    ]
    for index, changed in enumerate([*group_changes, *row_changes]):

        def switch(route):
            nonlocal real
            if real is None:
                response = route.fetch(max_redirects=0)
                assert response.status == 200
                real = response.json()
                assert real["version"] == prepared["id"]
                g = real["items"][0]["groups"][0]
                assert (g["step"], g["first"], g["count"]) == (1, 13, 2)
                assert g["membership"] == sha(b"13\n29\n")
            copy = deepcopy(real)
            item = copy["items"][0]
            (item["groups"][0] if index < len(group_changes) else item).update(changed)
            route.fulfill(json=copy)

        page.route("**/versions/*/records?offset=12&limit=8", switch, times=1)
        if index:
            page.locator("#reloadRecords").press("Enter")
        page.locator("#recordNumber").fill("13")
        page.locator("#recordGo").press("Enter")
        expect(box.get_by_role("alert")).to_be_focused()
        expect(box.get_by_role("alert")).to_contain_text("does not match")
        expect(page.locator("#traceChoice")).to_have_count(0)
    page.locator("#reloadRecords").press("Enter")
    page.locator("#recordNumber").fill("13")
    page.locator("#recordGo").press("Enter")
    expect(page.locator("#recordHeading")).to_contain_text("13–16 of 16")
    page.locator("#byField>summary").press("Enter")
    expect(page.locator("#fieldPage")).to_contain_text("Record 13 · 2 group members")
    expect(page.locator("#fieldRows")).to_contain_text("site12")
    page.get_by_text("Group membership digests", exact=True).press("Enter")
    expect(box).to_contain_text(sha(b"13\n29\n"))
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    print("Grouped member digest, seven group and six record substitutions checked beyond the preview")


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

        # Each replacement keeps the correct ID, total, offset and
        # ordinals. Even a valid lookup index can name the wrong sample.
        original = None
        for index, change in enumerate(
            [
                lambda rows: rows[2].update(right=[1]),
                lambda rows: rows[0].update(left=[2]),
                lambda rows: rows[1].update(right=[1]),
                lambda rows: rows[1].pop("missing"),
                lambda rows: rows[1]["missing"][0].update(reason="null"),
                lambda rows: rows[0]["values"].__setitem__(0, "1"),
                lambda rows: rows[0].update(clipped=[1]),
                lambda rows: rows[2]["values"].__setitem__(-1, "alpha"),
            ]
        ):

            def swap(route):
                nonlocal original
                assert urlsplit(route.request.url).netloc == host
                if original is None:
                    response = route.fetch(max_redirects=0)
                    assert response.status == 200
                    original = response.json()
                    assert original["items"][2]["right"] == [2]
                items = deepcopy(original["items"])
                change(items)
                assert items != original["items"]
                route.fulfill(json=dict(original, items=items))

            page.route("**/versions/*/records?offset=0&limit=8", swap, times=1)
            press("recordGo" if not index else "reloadRecords")
            notice = el("observationWindow").get_by_role("alert")
            expect(notice).to_contain_text("does not match")
            expect(notice).to_be_focused()
            expect(el("byField")).to_have_count(0)
            expect(el("followLink")).to_have_count(0)

        print("Eight substituted record values or source links withheld")
        press("reloadRecords")
        expect(el("recordHeading")).to_be_focused()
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
        grouped_pages(page, c)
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
