"""Verify an altered reference, inspect both checksums and find a discrepancy by keyboard."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path

from client import Client, service, sha
from comparisons import welch
from playwright.sync_api import expect, sync_playwright
from replay import shifted
from replay_browser import choose, enter, local, narrow
from runtime_identity import edited
from transform import assay, assay_schema, clean


def frames(bundle):
    files, sums = bundle
    parts = {**files, "checksums.sha256": sums.encode()}
    return b"".join(f"{key} {len(value)}\n".encode() + value for key, value in parts.items())


def sender(path):
    with service(path) as (host, code, _):
        c = Client(host, code)
        inputs = c.upload(c.dataset("Synthetic assay"), assay, assay_schema())
        study = c.fit(c.transform(inputs, clean), welch)
        return c.export(study)


def late_difference(page):
    # Simulate many slight changes before a single failed field. Keep
    # markup in the example label as text. Do not add it to a study.
    assert page.evaluate("""()=>{
        const sample=Array.from({length:64},(_,index)=>({
          reference:1,observed:index===63?2:1.0000000000001,within:index!==63,
          rule:"absolute plus relative",path:index===63?"estimates/<img>/66":"estimates/"+index
        }));
        const detached=document.createElement("article");
        detached.innerHTML=replayReview({first:"estimates",differences:["estimates"],
          estimates:{changed:67,failed:1,sample}});
        const tables=detached.querySelectorAll("table");
        return !detached.querySelector("img")&&tables.length===2&&
          tables[0].textContent.includes("estimates/<img>/66")&&
          tables[0].textContent.includes("Outside rule")&&
          tables[0].querySelectorAll("tbody tr").length===3&&
          tables[1].querySelectorAll("tbody tr").length===64&&
          detached.textContent.includes("Showing 64 of 67")&&
          libraryNames(null)==="Not recorded"&&libraryNames([])==="No complete report"&&
          libraryNames(["Haswell","Haswell"])==="Haswell · Haswell";
    }""")


def inspect(page, bundle):
    enter(page, "Replay")
    choose(page.locator("#bundle"), "assay.lcr", frames(bundle))
    page.locator("#trusted").fill(sha(bundle[0]["manifest.json"]))
    enter(page, "Inspect bundle")
    expect(page.locator("#permit")).to_be_visible()
    narrow(page)


def start(page):
    page.locator("#permit").press("Space")
    enter(page, "Import and replay")


def changed(browser, path, original, width, delta, expected):
    bundle = edited(shifted(original, delta) if delta else original, replace_build=True)
    before = sha(bundle[0]["environment.json"])
    after = sha(original[0]["environment.json"])
    assert before != after
    with service(path) as (host, code, _):
        c = Client(host, code)
        issues, seen = [], []
        page = local(browser, c, issues, seen)
        page.set_viewport_size(dict(width=width, height=760))
        page.emulate_media(color_scheme="dark" if width == 320 else "light")
        inspect(page, bundle)
        transfer = page.locator("#transfer")
        expect(transfer).to_contain_text("calculation environment differs")
        expect(transfer).to_contain_text("reference diagnostics as a temporary draft")
        assert not c.get("/datasets")["items"]
        start(page)
        expect(
            page.get_by_text("Fresh replay · " + expected + " · environment", exact=True)
        ).to_be_visible(timeout=40000)
        expect(page.locator("main .good")).to_have_count(0)
        report = page.get_by_role("heading", name="Replay differences").locator("..")
        expect(report).to_contain_text("First difference · The numerical environment changed.")
        report.get_by_text("Environment checksums", exact=True).press("Enter")
        expect(report.locator("code")).to_have_text([before, after])
        assert sum(method == "POST" and url.endswith("/drafts") for method, url in seen) == 2
        (saved,) = c.get("/runs")["items"]
        evidence = c.get("/runs/" + saved["id"])["verification"]
        assert evidence["environmentDigests"] == [before, after]
        assert evidence["state"] == expected and evidence["cache"] is False
        if delta:
            assert evidence["differences"] == ["environment", "diagnostics"]
            target = page.get_by_role("region", name="Diagnostics differences")
            target.focus()
            expect(target).to_be_focused()
            reference, replay = [
                json.loads(files[0]["diagnostics.jsonl"].splitlines()[-1])["normalQuantile"]
                for files in (bundle, original)
            ]
            assert reference - replay != 0
            expected_decision = (
                "Within rule"
                if abs(reference - replay) <= 1e-12 + 1e-10 * abs(reference)
                else "Outside rule"
            )
            expect(target.locator("tbody tr > *")).to_have_text(
                [
                    "diagnostics/6/normalQuantile",
                    str(reference),
                    str(replay),
                    "absolute plus relative",
                    expected_decision,
                ]
            )
            assert target.evaluate("node=>node.scrollWidth<=node.clientWidth+1")
        else:
            expect(report).to_contain_text("calculations agree exactly")
            expect(report.locator("table")).to_have_count(0)
            late_difference(page)
            enter(page, "Replay here")
            pending = "blasTargets" in json.loads(original[0]["environment.json"])
            expect(page.locator("#localReplay")).to_be_visible()
            assert ("selects its targets" in page.locator("main").inner_text()) == pending
            enter(page, "Confirm local replay")
            expect(page.get_by_text("Fresh replay · exact match", exact=True)).to_be_visible(
                timeout=40000
            )
            expect(page.get_by_role("heading", name="Replay differences")).to_have_count(0)
        narrow(page)
        page.context.close()
        assert not issues, issues
        print(width, expected, "environment and row evidence checked")


def changed_review(browser, path, original):
    with service(path) as (host, code, _):
        c = Client(host, code)
        issues, seen = [], []
        page = local(browser, c, issues, seen)
        # Before authorizing any upload, a change in the preview's list
        # of pending checks must invalidate the storage estimate.
        count = 0

        def pending(route):
            nonlocal count
            count += 1
            assert route.request.url == "http://" + host + "/api/v1/replays/inspect"
            response = route.fetch(max_redirects=0)
            assert response.ok
            view = response.json()
            if count == 1:
                view["blasPending"] = True
            else:
                view.pop("blasPending", None)
            route.fulfill(json=view)

        page.route("**/replays/inspect", pending)
        inspect(page, original)
        result = page.locator("#transfer")
        expect(result).to_contain_text("selects its targets")
        expect(result).to_contain_text("as a temporary draft")
        expect(result).not_to_contain_text("environment matches this library")
        start(page)
        expect(page.get_by_role("alert")).to_contain_text("Inspect this bundle again.")
        assert count == 2 and not c.get("/datasets")["items"]
        assert all(method == "GET" for method, _ in seen)
        page.context.close()
        assert not issues, issues
        print("Changed worker preview refused before saving any inputs")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-verify-") as root, sync_playwright() as pw:
        temp = Path(root)
        original = sender(temp / "sender")
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-background-networking", "--disable-component-update"],
        )
        try:
            changed_review(browser, temp / "review", original)
            for i, (width, delta, state) in enumerate(
                ((320, 0, "exact match"), (320, 1e-13, "within tolerance"), (1180, 1e-5, "different"))
            ):
                changed(browser, temp / str(i), original, width, delta, state)
        finally:
            browser.close()
