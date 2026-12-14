"""Preserve the current review when another study has the same title or a late response."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path

from client import Client, rights, service
from consent_browser import hold, ready, restore, submit
from motion import raw, recipe, schema
from playwright.sync_api import expect, sync_playwright
from replay_browser import enter, local, narrow

example = dict(rights, citation="LiteCompute synthetic examples", basis="Synthetic demonstration")


def open_study(page, dataset):
    enter(page, "Library")
    group = page.locator("#catalogue article").filter(has_text=dataset[:8])
    group.get_by_role("button", name="Motion", exact=True).press("Enter")
    expect(page.locator("#versions")).to_be_visible()


def open_run(page, dataset, run):
    open_study(page, dataset)
    enter(page, "Inspect " + run["id"][:8])
    expect(page.locator("#verify")).to_be_visible()
    narrow(page)


def examples(c, page):
    cm = dict(schema, columns=[schema["columns"][0], dict(schema["columns"][1], unit="cm")])
    fewer = dict(recipe, where=[dict(recipe["where"][0], bounds=["1", "5"])])
    cases = [
        ("rights", dict(example, originals=False, rows=False), schema, recipe, raw),
        ("units", example, cm, recipe, raw),
        ("selection", example, schema, fewer, raw),
        ("source", example, schema, recipe, raw.replace(b"4,8", b"4,9")),
        ("sample", example, schema, recipe, raw),
    ]
    for label, grant, meaning, choices, data in cases:
        dataset = c.dataset("Motion", grant)
        v = c.upload(dataset, data, meaning)
        run = c.fit(v, choices)
        open_run(page, dataset, run)
        assert page.locator("#correct").count() == int(label == "sample"), label
        if label == "units":
            expect(page.locator("main h1")).to_contain_text("cm/s")
        if label == "rights":
            enter(page, "Export")
            expect(page.locator("#mode option[value=full]")).to_have_count(0)
        print("Correction eligibility", label, "passed")
    enter(page, "Correct record 5")
    enter(page, "Confirm rights and validate")
    enter(page, "Freeze version")
    expect(page.locator("#preview")).to_be_enabled()
    (other,) = [
        row for row in c.get("/datasets/" + dataset + "/versions")["items"] if row["id"] != v["id"]
    ]
    assert c.get("/versions/" + other["id"])["parent"] == v["id"]
    assert c.get("/versions/" + v["id"]) == v
    print("Reviewed sample retained the original dataset and parent")


def away(page, method, path, button):
    hold(page, method, path)
    submit(page, button)
    ready(page)
    enter(page, "Library")
    expect(page.locator("#import")).to_be_visible()
    # A familiar element in a replacement view is never a valid target
    # for the original response.
    enter(page, "Import a table")
    expect(page.locator("#file")).to_be_visible()
    page.locator("#title").fill("Current study")
    restore(page)
    assert page.locator("#file").count() == 1, path
    expect(page.locator("#title")).to_have_value("Current study")
    expect(page.get_by_role("alert")).to_have_count(0)
    narrow(page)
    print("Review preserved across", path)


def navigation(c, page, seen):
    d = c.dataset("Motion", example)
    v = c.upload(d, raw, schema)
    r = c.fit(v, recipe)
    other = c.fit(v, recipe)
    open_run(page, d, r)
    away(page, "POST", "/replays/preview", "#verify")
    for method, path in [
        ("POST", "/replays"),
        ("GET", "/jobs/*"),
        ("GET", "/runs/*"),
        ("GET", "/compare"),
    ]:
        open_run(page, d, r)
        if path == "/compare":
            seen.clear()
            open_run(page, d, other)
            assert not any(url.endswith("/compare") for _, url in seen)
            enter(page, "Compare runs")
            page.locator("#reference").select_option(r["id"])
            away(page, method, path, "#checkDifference")
            assert sum(url.endswith("/compare") for _, url in seen) == 1
            open_run(page, d, r)
        enter(page, "Replay here")
        away(page, method, path, "#localReplay")
    open_run(page, d, r)
    enter(page, "Change choices")
    page.locator("#missing").select_option("complete_pairs")
    enter(page, "Preview selection")
    away(page, "POST", "/jobs", "#run")
    for path, button in [("/datasets", "#review"), ("/drafts", "#review"), ("/versions", "#freeze")]:
        enter(page, "Library")
        enter(page, "Open Motion sample")
        if button == "#freeze":
            enter(page, "Confirm rights and validate")
        expect(page.locator(button)).to_be_enabled()
        seen.clear()
        away(page, "POST", path, button)
        sent = [url for method, url in seen if method == "POST"]
        assert sent[-1].endswith(path)
        assert not any(url.endswith("/inspect") or url.endswith("/schema") for _, url in seen), path
    assert c.get("/versions/" + v["id"]) == v
    print("Late responses left the new import and earlier version intact")


def bindings(c, page):
    d = c.dataset("Motion", example)
    version = c.upload(d, raw, schema)
    other = c.upload(d, raw.replace(b"4,8", b"4,9"), schema, parent=version["id"])
    start = c.fit(version, recipe)
    fewer = dict(recipe, where=[dict(recipe["where"][0], bounds=["0", "3"])])
    end = c.fit(other, fewer)
    listed = c.get("/runs?dataset=" + d)["items"]
    assert len(listed) == 2
    a, b = [next(r for r in listed if r["id"] == x["id"]) for x in (start, end)]
    assert a["counts"] == dict(total=7, selected=6, used=5)
    assert b["counts"] == dict(total=7, selected=4, used=4)
    open_run(page, d, end)
    box = page.locator("#comparison")
    caption = box.locator("p").filter(has_text="Current run")
    choice = page.locator("#reference")
    enter(page, "Compare runs")
    expect(choice).to_be_enabled()
    assert "undefined" not in caption.inner_text(), "Missing method in the current run caption"
    expect(caption).to_contain_text(end["recipe"]["method"])
    expect(caption).to_contain_text("7 present · 4 selected · 4 used")
    expect(choice.locator("option")).to_contain_text("7 present · 6 selected · 5 used")
    expect(page.locator("#chosenReference")).to_contain_text("7 present · 6 selected · 5 used")
    expect(page.locator("#chosenReference")).to_contain_text(start["recipe"]["method"])
    narrow(page)

    # Every reference comes from the requested dataset. A damaged or
    # unrelated response must leave no previous option to select.
    listing = "**/api/v1/runs?dataset=*&offset=0&limit=11"
    message = "The list of saved runs is unavailable"
    for rows in (
        [None],
        [a, a],
        [dict(a, id="bad")],
        [dict(a, dataset=other["id"])],
        [dict(a, version="")],
        [dict(a, method=None)],
        [dict(a, created=10**17)],
        [dict(a, counts=dict(total=7, selected=4, used=5))],
        [dict(a, counts=dict(total=7, selected=8, used=5))],
        [dict(a, counts=dict(total=7, selected=6, used=True))],
        [dict(a, id="A" * 25 + k) for k in "ABCDEFGHIJKL"],
    ):
        page.route(listing, lambda route: route.fulfill(json={"items": rows}), times=1)
        enter(page, "Compare runs")
        expect(page.get_by_role("alert")).to_contain_text(message)
        expect(choice).to_have_count(0)
        expect(page.locator("#verify")).to_be_enabled()

    open_study(page, d)
    history = page.locator("#history")
    expect(history.locator("article")).to_have_count(2)
    expect(history).to_contain_text("7 present · 6 selected · 5 used")
    expect(history).to_contain_text("7 present · 4 selected · 4 used")
    for index in range(2):
        if version["id"][:8] in page.locator(f"#v{index}").inner_text():
            break
    else:
        raise AssertionError("Missing original version")
    target = "**/api/v1/runs?*version=" + version["id"]
    page.route(target, lambda route: route.fulfill(json={"items": [b]}), times=1)
    page.locator(f"#filterRuns{index}").press("Enter")
    expect(page.get_by_role("alert")).to_contain_text(message)
    expect(history.locator("article")).to_have_count(0)
    history.get_by_role("button", name="Retry history").press("Enter")
    expect(history.locator("article")).to_have_count(1)
    expect(history).to_contain_text(start["id"][:8])
    expect(page.get_by_role("alert")).to_have_count(0)
    for item, payload in (
        ("/runs/" + start["id"], end),
        ("/runs/" + start["id"], dict(start, result=dict(start["result"], counts=b["counts"]))),
        ("/runs/" + start["id"], dict(start, recipe=dict(recipe, method="wrong@1.0.0"))),
        ("/versions/" + version["id"], other),
    ):
        page.route("**/api/v1" + item, lambda route: route.fulfill(json=payload), times=1)
        history.locator("#run0").press("Enter")
        expect(page.get_by_role("alert")).to_contain_text("The run does not match this history entry")
        expect(page.locator("#verify")).to_have_count(0)

    history.locator("#run0").press("Enter")
    expect(page.locator("#verify")).to_be_enabled()
    expect(page.get_by_role("alert")).to_have_count(0)
    narrow(page)
    print("Both method captions, two masks, 12 invalid lists and four mismatched records checked")


def history(c, page):
    d = c.dataset("Motion", example)
    original = c.upload(d, raw, schema)
    updated = c.upload(d, raw.replace(b"4,8", b"4,9"), schema, parent=original["id"])
    runs = [c.fit(v, recipe) for v in (original, updated)]
    open_study(page, d)
    box = page.locator("#history")
    expect(box.locator("article")).to_have_count(2)
    expect(page.locator("#versions article")).to_have_count(2)
    buttons = [page.locator(f"#v{i}").inner_text().split()[-1] for i in range(2)]
    versions = [original, updated]
    if buttons[0] == updated["id"][:8]:
        versions.reverse()
        runs.reverse()
    assert buttons == [v["id"][:8] for v in versions]

    def choose(i):
        page.locator(f"#filterRuns{i}").press("Enter")
        expect(box.locator("article")).to_have_count(1)
        expect(box).to_contain_text(runs[i]["id"][:8])

    for i, width in enumerate((320, 1180)):
        page.set_viewport_size({"width": width, "height": 850})
        hold(page, "GET", "/runs")
        submit(page, f"#filterRuns{1 - i}")
        ready(page)
        choose(i)
        restore(page)
        assert runs[i]["id"][:8] in box.inner_text(), "Late version filter replaced the new history"
        expect(box).not_to_contain_text(runs[1 - i]["id"][:8])
        narrow(page)
        # Loading an old record while a new filter is being chosen cannot
        # navigate away from the requested version.
        hold(page, "GET", "/runs/*")
        submit(page, "#run0")
        ready(page)
        choose(1 - i)
        restore(page)
        expect(page.locator("#verify")).to_have_count(0)
        expect(box).to_contain_text(runs[1 - i]["id"][:8])
        narrow(page)
        print(width, "newer version filter protected against a late history page and run read")
        enter(page, "Show all runs")
        expect(box.locator("article")).to_have_count(2)


def incomplete(c, page):
    d = c.dataset("Motion", example)
    v = c.upload(d, raw, schema)
    r = c.fit(v, recipe)
    open_run(page, d, r)
    enter(page, "Replay here")
    # The calculation and diagnostic records exist before the second
    # comparison read. A busy comparison must not hide a successful fit.
    path = "**/api/v1/runs/*/compare?*"
    requests = []

    def busy(route):
        assert route.request.method == "GET" and route.request.url.startswith(
            "http://" + c.host + "/api/v1/runs/"
        )
        requests.append("held")
        route.fulfill(status=429, json={"error": {"code": "CAPACITY", "message": "Busy"}})

    page.route(path, busy, times=1)
    with page.expect_response(path) as response:
        enter(page, "Confirm local replay")
    assert response.value.status == 429 and requests == ["held"]
    (current,) = [x for x in c.get("/runs?dataset=" + d)["items"] if x["id"] != r["id"]]
    assert c.get("/runs/" + current["id"])["verification"]["state"] == "exact match"
    expect(page.locator("main")).to_contain_text("Fresh replay · exact match")
    expect(page.locator("#comparison")).to_contain_text("Comparison unavailable")
    expect(page.locator("#verify")).to_be_enabled()
    expect(page.locator("#export")).to_be_enabled()
    enter(page, "Compare runs")
    page.locator("#reference").select_option(r["id"])
    enter(page, "Compare with current")
    detail = page.locator("#difference")
    expect(detail).to_contain_text("All compared layers match.")
    page.route(path, busy, times=1)
    enter(page, "Compare with current")
    expect(page.get_by_role("alert")).to_contain_text("CAPACITY")
    expect(detail).to_be_empty()
    assert requests == ["held", "held"]
    enter(page, "Compare with current")
    expect(detail).to_contain_text("All compared layers match.")
    expect(page.get_by_role("alert")).to_have_count(0)
    narrow(page)
    print(
        "Successful replay remained inspectable during a busy comparison. Manual failure cleared the previous comparison."
    )

    # Issue an automatic comparison for a second replay. While its
    # response is held, select a different saved fit explicitly.
    changed = c.fit(c.upload(d, raw.replace(b"4,8", b"4,9"), schema, parent=v["id"]), recipe)
    enter(page, "Replay here")
    hold(page, "GET", "/compare")
    submit(page, "#localReplay")
    ready(page)
    expect(page.locator("main")).to_contain_text("Fresh replay · exact match")
    expect(page.locator("#comparison")).to_contain_text("Checking the saved reference")
    enter(page, "Compare runs")
    reference = page.locator("#reference")
    reference.select_option(changed["id"])
    enter(page, "Compare with current")
    expect(detail).to_contain_text("Slope changed from 2.2 to 2 m/s")
    restore(page)
    expect(reference).to_have_value(changed["id"])
    expect(detail).to_contain_text("Slope changed from 2.2 to 2 m/s")

    # Changing a choice and changing it back is still a new decision.
    hold(page, "GET", "/compare")
    submit(page, "#checkDifference")
    ready(page)
    reference.select_option(r["id"])
    expect(page.locator("#chosenReference")).to_contain_text(r["id"][:8])
    reference.select_option(changed["id"])
    expect(page.locator("#chosenReference")).to_contain_text(changed["id"][:8])
    restore(page)
    expect(detail).to_be_empty()
    enter(page, "Compare with current")
    expect(detail).to_contain_text("Slope changed from 2.2 to 2 m/s")
    narrow(page)
    print("Manual reference and repeated choice protected from late automatic and manual replies")

    # A page request and the top-level Compare runs button are separate
    # controls. Reopening the first page supersedes the older page request.
    for _ in range(8):
        c.fit(v, recipe)
    assert len(c.get("/runs?dataset=" + d + "&limit=15")["items"]) == 12
    listing = "**/api/v1/runs?dataset=*&offset=10&limit=11"
    for status, width in ((200, 320), (429, 1180)):
        page.set_viewport_size({"width": width, "height": 850})
        enter(page, "Compare runs")
        following = page.locator("#refNext")
        expect(following).to_be_enabled()
        first = reference.input_value()
        if status == 429:
            page.route(
                listing,
                lambda route: route.fulfill(
                    status=429, json={"error": {"code": "CAPACITY", "message": "Busy"}}
                ),
                times=1,
            )
        hold(page, "GET", "/runs")
        with page.expect_response(listing) as response:
            submit(page, "#refNext")
        ready(page)
        assert response.value.status == status
        enter(page, "Compare runs")
        expect(reference).to_have_value(first)
        enter(page, "Compare with current")
        expect(detail).to_contain_text("What changed?")
        saved = detail.inner_text()
        restore(page)
        assert reference.input_value() == first, "Late second page replaced the current reference"
        assert detail.inner_text() == saved
        expect(page.get_by_role("alert")).to_have_count(0)
        expect(following).to_be_enabled()
        following.press("Enter")
        expect(page.locator("#refBack")).to_be_enabled()
        expect(detail).to_be_empty()
        assert reference.input_value() != first
        page.locator("#refBack").press("Enter")
        expect(reference).to_have_value(first)
        expect(reference).to_be_focused()
        narrow(page)
        print(width, "late reference list", status, "left the explicit comparison intact")

    # An error on the active list needs an explicit retry.
    for status, body, message in (
        (429, {"error": {"code": "CAPACITY", "message": "Busy"}}, "CAPACITY"),
        (200, {"items": None}, "The list of saved runs is unavailable"),
    ):
        page.route(listing, lambda route: route.fulfill(status=status, json=body), times=1)
        following.press("Enter")
        expect(page.get_by_role("alert")).to_contain_text(message)
        expect(page.locator("#comparison")).to_contain_text("Use Compare runs to retry.")
        expect(reference).to_have_count(0)
        expect(page.locator("#verify")).to_be_enabled()
        enter(page, "Compare runs")
        expect(reference).to_have_value(first)
        expect(page.get_by_role("alert")).to_have_count(0)
        expect(detail).to_be_empty()
        narrow(page)
    print("A busy or incomplete page required a retry and preserved the result")


def grants(c, page):
    d = c.dataset("Shared example", example)
    c.dataset("Next study", example)
    for action in ("change", "clear", "leave", "duration", "search", "connection"):
        # A synthetic transport interruption keeps one pending record in
        # the test library. The UI must never treat that as a successful revoke.
        def lost_connection(route):
            if route.request.method == "DELETE":
                return route.abort()
            return route.fallback()

        if action == "connection":
            page.route("**/api/v1/clients/*", lost_connection)
        enter(page, "Settings")
        enter(page, "Clients")
        enter(page, "Shared example · " + d[:8])
        approve = page.locator("#approveGrant")
        approve.check()
        hold(page, "POST", "/clients")
        submit(page, "#issueGrant")
        ready(page)
        assert len(c.get("/clients")["items"]) == 1
        if action == "change":
            page.get_by_role("button", name="Next study · ").press("Enter")
        elif action in ("clear", "connection"):
            approve.uncheck()
            approve.check()
        elif action == "duration":
            page.locator("#minutes").select_option("10")
            expect(approve).not_to_be_checked()
            approve.check()
        elif action == "search":
            page.locator("#grantSearch input").fill("Next study")
            enter(page, "Find")
            expect(page.locator("#grantMatches")).not_to_contain_text("Shared example")
        else:
            enter(page, "Library")
        restore(page)
        assert page.locator("#grantToken").count() == 0
        if action == "connection":
            page.unroute("**/api/v1/clients/*", lost_connection)
            expect(page.get_by_role("alert")).to_contain_text("Revocation could not be confirmed")
            assert len(c.get("/clients")["items"]) == 1
            enter(page, "Clients")
            enter(page, "Revoke grant")
            expect(page.locator("#clients")).to_contain_text("No active grants")
        assert not c.get("/clients")["items"]
        if action == "leave":
            expect(page.locator("#import")).to_be_visible()
        if action == "change":
            expect(page.locator("#grantReview")).to_contain_text("Next study")
        if action in ("clear", "duration"):
            expect(approve).not_to_be_checked()
            expect(page.get_by_role("alert")).to_contain_text("revoked")
        narrow(page)
        print("Revoked pending client grant after", action)


def run(browser, root):
    for i, test in enumerate((examples, navigation, incomplete, grants, history, bindings)):
        with service(root / test.__name__) as (host, code, _):
            c = Client(host, code)
            errors, seen = [], []
            page = local(browser, c, errors, seen)
            if i == 1:
                page.set_viewport_size({"width": 1180, "height": 910})
                test(c, page, seen)
            else:
                test(c, page)
            page.context.close()
            assert not errors, errors


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-navigation-") as root,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-background-networking", "--disable-component-update"],
        )
        try:
            run(browser, Path(root))
        finally:
            browser.close()
