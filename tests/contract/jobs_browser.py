"""Recover a study job without repeating it or presenting a different result."""

# SPDX-License-Identifier: Apache-2.0
from client import lab
from formats import col
from motion import raw, recipe, schema
from navigation_browser import open_run, open_study
from playwright.sync_api import expect, sync_playwright
from replay_browser import enter, local, narrow
from validation import cancel, submit


def jobs(page, dataset):
    open_study(page, dataset)
    page.get_by_text("Inspect jobs", exact=True).press("Enter")
    expect(page.locator("#reloadJobs")).to_be_enabled()


def active(c, page, seen):
    d = c.dataset("Motion")
    v = c.upload(d, raw, schema)
    path = "/versions/" + v["id"]
    _, headers = c.call("POST", path + "/preview", recipe)
    # Keep the single small-profile slot occupied during a keyboard cancellation.
    source = b"x\n" + b"1234567\n" * 480000
    drafts = [c.post("/datasets/" + d + "/drafts", source) for _ in range(2)]
    spec = dict(format="csv", columns=[col("x", "int64", unit="1")])
    jobs(page, d)
    pending = []
    try:
        for draft in drafts:
            pending.append(submit(c, draft, spec)[0])
        queued = c.post(path + "/jobs", recipe, match=headers["ETag"], expected=202)
        assert c.get("/jobs/" + queued["id"])["state"] == "queued"
        enter(page, "Refresh jobs")
        enter(page, "Review job " + queued["id"][:8])
        expect(page.locator("#jobState")).to_have_text("Queued")
        expect(page.locator("main")).to_contain_text(v["id"][:8])
        expect(page.locator("main")).to_contain_text(recipe["method"])
        enter(page, "Cancel job")
        expect(page.locator("#jobState")).to_have_text("Cancelled")
        expect(page.locator("#cancel,#openJobRun")).to_have_count(0)
        check = c.get("/jobs/" + queued["id"])
        assert check["state"] == "cancelled" and "run" not in check
        assert c.get("/runs?dataset=" + d)["items"] == []
        assert [p for method, p in seen if method != "GET"] == [
            "/api/v1/jobs/" + queued["id"] + "/cancel"
        ]
        narrow(page)
    finally:
        for draft in reversed(pending):
            cancel(c, draft)
    enter(page, "Review choices")
    expect(page.locator("#preview")).to_be_enabled()
    assert len(c.get("/jobs?dataset=" + d)["items"]) == 1
    print("One queued calculation cancelled from history. Choices reopened without submission")


def history(c, page, seen):
    d = c.dataset("Motion")
    v = c.upload(d, raw, schema)
    a = c.fit(v, recipe)
    b = c.fit(v, dict(recipe, where=[dict(recipe["where"][0], bounds=["1", "5"])]))
    jobs(page, d)
    label = "Review job " + a["job"][:8]
    path = "**/api/v1/jobs/" + a["job"]
    job = c.get("/jobs/" + a["job"])
    for replacement in (
        c.get("/jobs/" + b["job"]),
        dict(job, version=b["id"]),
        dict(job, recipe=dict(job["recipe"], method="wrong")),
        dict(job, run=b["id"]),
    ):
        page.route(path, lambda r: r.fulfill(json=replacement), times=1)
        enter(page, label)
        expect(page.get_by_role("alert")).to_contain_text("does not match this job")
        expect(page.locator("#cancel,#openJobRun")).to_have_count(0)
        enter(page, "Check job")
        expect(page.locator("#jobState")).to_have_text("Succeeded")
        enter(page, "Study history")
        page.get_by_text("Inspect jobs", exact=True).press("Enter")
    enter(page, label)
    expect(page.locator("#jobState")).to_have_text("Succeeded")
    for wrong in (b, dict(a, job=b["job"]), dict(a, recipe=b["recipe"])):
        page.route("**/api/v1/runs/" + a["id"], lambda r: r.fulfill(json=wrong), times=1)
        enter(page, "Open saved result")
        expect(page.get_by_role("alert")).to_contain_text("result does not match this job")
        expect(page.locator("#verify")).to_have_count(0)
    enter(page, "Open saved result")
    expect(page.locator("#verify")).to_be_enabled()
    expect(page.locator("main")).to_contain_text("Run " + a["id"][:8])
    assert not [p for method, p in seen if method != "GET"]
    narrow(page)
    print("Four substituted statuses and three different saved results refused. Original reopened")


def retry(c, page, seen):
    d = c.dataset("Motion")
    v = c.upload(d, raw, schema)
    a = c.fit(v, recipe)
    page.set_viewport_size({"width": 1180, "height": 850})
    for fault in ("wrong job", "busy", "wrong result"):
        open_run(page, d, a)
        # Start before the asynchronous preview so its arrival cannot race the reset.
        seen.clear()
        enter(page, "Replay here")
        if fault == "wrong job":
            old = c.get("/jobs/" + a["job"])
            page.route("**/api/v1/jobs/*", lambda route: route.fulfill(json=old), times=1)
        if fault == "busy":
            page.route("**/api/v1/jobs/*", lambda route: route.fulfill(status=429, json={}), times=1)
        if fault == "wrong result":
            page.route("**/api/v1/runs/*", lambda route: route.fulfill(json=a), times=1)
        enter(page, "Confirm local replay")
        expect(page.locator("#checkJob")).to_be_enabled(timeout=4000)
        expect(page.locator("#verify")).to_have_count(0)
        expect(page.get_by_role("alert")).to_be_visible()
        expect(page.locator("#cancel")).to_have_count(0)
        enter(page, "Check job")
        expect(page.locator("main")).to_contain_text("Fresh replay · exact match")
        expect(page.locator("main")).not_to_contain_text("Run " + a["id"][:8])
        replay = "/api/v1/runs/" + a["id"] + "/replays"
        assert [(m, p) for m, p in seen if m != "GET"] == [
            ("POST", replay + "/preview"),
            ("POST", replay),
        ]
        narrow(page)
    items = c.get("/jobs?dataset=" + d)["items"]
    assert len(items) == 4 and all(j["state"] == "succeeded" for j in items)
    print("Late result, wrong job and 429 recovered without a second calculation")


def uncertain(c, page, seen):
    d = c.dataset("Motion")
    a = c.fit(c.upload(d, raw, schema), recipe)
    path = "**/api/v1/runs/" + a["id"] + "/replays"
    for fault in ("disconnected", "location", "method", "reference"):
        open_run(page, d, a)
        enter(page, "Replay here")
        submitted = []

        def interrupt(route):
            response = route.fetch(max_redirects=0)
            assert response.status == 202
            job = response.json()
            submitted.append(job["id"])
            if fault == "disconnected":
                route.abort("failed")
                return
            if fault == "location":
                route.fulfill(
                    response=response,
                    headers={**response.headers, "location": "/api/v1/jobs/" + a["job"]},
                )
                return
            if fault == "method":
                job["recipe"]["method"] = "another@1"
            if fault == "reference":
                job["referenceRun"] = a["job"]
            route.fulfill(response=response, json=job)

        page.route(path, interrupt, times=1)
        enter(page, "Confirm local replay")
        expect(page.get_by_role("alert")).to_contain_text("could not be confirmed", timeout=3000)
        expect(page.locator("#localReplay,#cancel,#checkJob")).to_have_count(0)
        assert len(submitted) == 1
        saved = c.wait(dict(id=submitted[0]))
        assert saved["verification"]["state"] == "exact match"
        enter(page, "Study history")
        page.get_by_text("Inspect jobs", exact=True).press("Enter")
        enter(page, "Review job " + submitted[0][:8])
        enter(page, "Open saved result")
        expect(page.locator("main")).to_contain_text("Recorded replay · exact match")
        expect(page.locator("main")).to_contain_text("Run " + saved["id"][:8])
        narrow(page)
    assert len(c.get("/jobs?dataset=" + d)["items"]) == 5
    print("Recovered four accepted replays after losing or changing the confirmation")


def completion(c, page, seen):
    d = c.dataset("Motion")
    v = c.upload(d, raw, schema)
    r = c.fit(v, recipe)
    job = c.get("/jobs/" + r["job"])
    assert job["state"] == "succeeded"
    before = dict(job, state="running", progress=10)
    del before["run"]
    # Preserve the earlier view, then let the real cancellation read the
    # committed result. Finishing first must never look like cancellation.
    summary = dict(
        id=job["id"],
        created=job["created"],
        version=v["id"],
        dataset=d,
        method=recipe["method"],
        state="running",
        run="",
    )
    page.route("**/api/v1/jobs?*", lambda route: route.fulfill(json={"items": [summary]}), times=1)
    page.route("**/api/v1/jobs/" + r["job"], lambda route: route.fulfill(json=before), times=1)
    jobs(page, d)
    enter(page, "Review job " + r["job"][:8])
    expect(page.locator("#jobState")).to_have_text("Running")
    enter(page, "Cancel job")
    expect(page.locator("#jobState")).to_have_text("Succeeded")
    expect(page.locator("#cancel")).to_have_count(0)
    enter(page, "Open saved result")
    expect(page.locator("main")).to_contain_text("Run " + r["id"][:8])
    assert c.get("/runs/" + r["id"]) == r and c.get("/jobs/" + r["job"]) == job
    narrow(page)
    print("A completed run remained available when cancellation arrived too late")


def run(browser, test):
    with lab() as c:
        seen, errors = [], []
        page = local(browser, c, errors, seen)
        try:
            test(c, page, seen)
            assert not errors, errors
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
            for test in (retry, history, active, uncertain, completion):
                run(browser, test)
        finally:
            browser.close()
