"""Study navigation keeps the selected version and original bytes together."""

# SPDX-License-Identifier: Apache-2.0
from copy import deepcopy

from client import lab
from consent_browser import hold, ready, restore, submit
from motion import raw, recipe, schema
from navigation_browser import open_study
from playwright.sync_api import expect, sync_playwright
from replay_browser import enter, local, narrow


def fixture(c):
    dataset = c.dataset("Motion")
    first = c.upload(dataset, raw, schema)
    change = raw.replace(b"4,8", b"4,9")
    second = c.upload(dataset, change, schema, parent=first["id"])
    runs = [c.fit(v, recipe) for v in (first, second)]
    return dataset, [first, second], runs


def filtered(c, page):
    dataset, versions, runs = fixture(c)
    open_study(page, dataset)
    box = page.locator("#history")
    expect(box.locator("article")).to_have_count(2)
    ids = [v["id"][:8] for v in versions]
    first = page.locator("#v0").inner_text().split()[-1]
    expected = runs[1 - ids.index(first)]["id"][:8]
    for width, button in ((320, "#v0"), (1180, "#replace0")):
        page.set_viewport_size({"width": width, "height": 810})
        hold(page, "GET", "/versions/*")
        submit(page, button)
        ready(page)
        page.locator("#filterRuns1").press("Enter")
        expect(box.locator("article")).to_have_count(1)
        expect(box).to_contain_text(expected)
        restore(page)
        assert box.count() == 1, "Late Open or New version displaced the selected history"
        expect(box).to_contain_text(expected)
        narrow(page)
        enter(page, "Show all runs")
        expect(box.locator("article")).to_have_count(2)
    print("Late Open and New version left the newest filter intact")


def versions(c, page):
    dataset, pair, _ = fixture(c)
    open_study(page, dataset)
    expect(page.locator("#versions article")).to_have_count(2)
    target, other = pair
    i = 0 if target["id"][:8] in page.locator("#v0").inner_text() else 1
    path = "**/api/v1/versions/" + target["id"]
    bad_unit = deepcopy(target)
    bad_unit["table"]["schema"]["columns"][1]["unit"] = "cm"
    mismatches = [
        other,
        dict(target, dataset=c.dataset("Other")),
        dict(target, note="Other"),
        dict(target, created=target["created"] + 1),
        dict(target, raw=target["material"]),
        dict(target, table=dict(target["table"], rows=9)),
        bad_unit,
        dict(target, reviewUnits=True),
    ]
    for j, payload in enumerate(mismatches):
        page.route(path, lambda route: route.fulfill(json=payload), times=1)
        page.locator(("#replace" if j % 2 else "#v") + str(i)).press("Enter")
        expect(page.get_by_role("alert")).to_contain_text(
            "does not match this version entry", timeout=3000
        )
        assert page.locator("#preview,#file").count() == 0
    review = page.locator("#reviewV" + str(i))
    page.route(path, lambda route: route.fulfill(json=other), times=1)
    review.locator("summary").press("Enter")
    expect(review).to_contain_text("Refresh the version list")
    expect(review).not_to_contain_text(other["id"])
    review.locator("summary").press("Enter")
    expect(review.locator("pre")).to_be_empty()
    review.locator("summary").press("Enter")
    expect(review).to_contain_text(target["id"])
    page.locator("#v" + str(i)).press("Enter")
    expect(page.locator("#preview")).to_be_enabled()
    expect(page.locator("main")).to_contain_text(target["id"][:8])
    narrow(page)
    print("Eight mismatched versions and a wrong inline review refused before opening the original")


def drafts(c, page):
    dataset = c.dataset("Motion")
    directory = "/datasets/" + dataset + "/drafts"
    a = c.post(directory, raw)
    b = c.post(directory, raw.replace(b"4,8", b"4,9"))
    path = "**/api/v1/drafts/" + a["id"]
    label = "Review " + a["id"][:8]
    open_study(page, dataset)
    for changed in (
        b,
        dict(a, raw=b["raw"]),
        dict(a, raw=dict(a["raw"], bytes=1)),
        dict(a, parent=b["id"]),
    ):
        page.route(path, lambda route: route.fulfill(json=changed), times=1)
        enter(page, label)
        expect(page.get_by_role("alert")).to_contain_text(
            "does not match the selected draft", timeout=3000
        )
        expect(page.locator("#loadingReview,#inspectAgain,#freeze")).to_have_count(0)
        enter(page, "Study history")
    page.route(path, lambda route: route.fulfill(status=404, json={}), times=1)
    enter(page, label)
    expect(page.locator("#loadingReview,#inspectAgain,#freeze")).to_have_count(0)
    enter(page, "Study history")
    enter(page, label)
    expect(page.locator("#inspectAgain")).to_be_enabled()
    expect(page.locator("main")).to_contain_text(a["id"][:8])
    narrow(page)
    print("Four changed drafts and an expired read stopped. Reopening the original passed")


def unavailable(c, page):
    dataset, pair, _ = fixture(c)
    path = "**/api/v1/datasets/" + dataset + "/versions?*"
    attempts = []

    def fail(route):
        attempts.append(route.request.url)
        route.fulfill(status=429, json={})

    page.route(path, fail, times=1)
    open_study(page, dataset)
    expect(page.locator("#versions")).to_contain_text("Versions unavailable", timeout=3000)
    expect(page.locator("#history article")).to_have_count(2)
    enter(page, "Retry versions")
    expect(page.locator("#versions article")).to_have_count(2)
    expect(page.get_by_role("alert")).to_have_count(0)
    assert len(attempts) == 1
    narrow(page)
    print("A failed list read left saved runs usable and could be retried")


def run(browser, test):
    with lab() as c:
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        try:
            test(c, page)
            assert not errors, errors
            assert not [p for method, p in seen if method != "GET"]
        finally:
            page.context.close()


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-background-networking", "--disable-component-update"],
        )
        try:
            for test in (filtered, versions, drafts, unavailable):
                run(browser, test)
        finally:
            browser.close()
