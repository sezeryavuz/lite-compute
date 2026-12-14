"""Exercise owner actions in a private library with synthetic rows only."""

# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from client import Client, service, sha
from formats import col
from motion import raw, recipe, schema
from playwright.sync_api import expect, sync_playwright


def compare_precision(c, page, press):
    # Five observations with mean time 2 and sum of squared deviations 10.
    # An endpoint shift e changes the slope by e/5 and intercept by -e/5.
    # A shift at the centre changes only the intercept, by e/5.
    dataset = c.dataset("Small changes")
    reference = c.fit(c.upload(dataset, raw, schema), recipe)
    page.set_viewport_size({"width": 320, "height": 750})

    def difference(previous, corrected):
        data = raw.replace(previous, corrected)
        current = c.fit(c.upload(dataset, data, schema), recipe)
        press("Library")
        press("Small changes")
        press("Inspect " + current["id"][:8])
        press("Compare runs")
        page.locator("#reference").select_option(reference["id"])
        press("Compare with current")
        detail = page.locator("#difference")
        expect(detail.get_by_text("What changed?", exact=True)).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        return detail

    tiny = difference(b"4,8", b"4,8.000001")
    expect(tiny).not_to_contain_text("Slope changed from 2 to 2 m/s")
    expect(tiny).to_contain_text("distance (m) changed from 8 to 8.000001")
    expect(tiny).to_contain_text("Slope changed from 2/1 to 10000001/5000000 m/s")
    expect(tiny).to_contain_text("Intercept changed from 0/1 to -1/5000000 m")
    expect(tiny).to_contain_text("round to the same value")
    cursor = tiny.get_by_role("slider")
    expect(cursor).to_have_value("100")
    expect(tiny.locator(".fitReadout dd").last).to_have_text("3/5000000 m")
    cursor.press("Home")
    expect(tiny.locator(".fitReadout dd").last).to_have_text("-1/5000000 m")
    expect(page.locator("main")).to_contain_text("Intercept -1/5000000 m")
    centre = difference(b"2,4", b"2,5")
    expect(centre).not_to_contain_text("Slope changed")
    expect(centre).to_contain_text("Slope stayed at 2 m/s")
    expect(centre).to_contain_text("Intercept changed from 0 to 0.2 m")
    excluded = difference(b"6,30", b"6,31")
    expect(excluded).to_contain_text("Record 7 · distance (m) changed from 30 to 31")
    expect(excluded).to_contain_text("Slope stayed at 2 m/s")
    expect(excluded).to_contain_text("Intercept stayed at 0 m")
    expect(excluded).to_contain_text("The same row positions were used.")
    expect(excluded.get_by_role("slider")).to_have_count(0)


def run(browser, root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        ds = c.dataset("Motion")
        version = c.upload(ds, raw, schema)
        r = c.fit(version, recipe)
        other = c.dataset("Withdrawal test")
        c.upload(other, raw, schema)
        page = browser.new_page(viewport={"width": 640, "height": 800})
        page.set_default_timeout(8000)
        site = "http://" + host
        errors = []
        urls = []

        def local(route):
            url = route.request.url
            if urlsplit(url).netloc != host:
                errors.append("external request")
                return route.abort()
            urls.append(url)
            route.continue_()

        def fit():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        def press(name):
            b = page.get_by_role("button", name=name, exact=True)
            b.focus()
            page.keyboard.press("Enter")

        page.context.add_cookies(
            [
                dict(
                    name="lc_session",
                    value=c.headers["Cookie"].split("=", 1)[1],
                    url=site,
                    httpOnly=True,
                    sameSite="Strict",
                )
            ]
        )
        page.route("**/*", local)
        page.on("pageerror", lambda e: errors.append(e.name))
        page.goto(site + "/")
        press("Settings")
        press("Storage")
        expect(page.locator("#space")).to_contain_text("Last backup")
        expect(page.get_by_role("alert")).to_contain_text("No current backup")
        expect(page.locator("#space")).to_contain_text("Background jobs · 1 total")
        expect(page.locator("#space")).to_contain_text("analysis worker")
        page.set_viewport_size({"width": 320, "height": 780})
        fit()
        page.set_viewport_size({"width": 640, "height": 800})
        fit()
        database = root / "catalog.sqlite"
        prior = sha(database.read_bytes())
        press("Preview cleanup")
        expect(page.locator("#sweep")).to_contain_text("No eligible items.")
        assert sha(database.read_bytes()) == prior
        press("Clients")
        page.get_by_role("button", name="Motion · " + ds[:8]).click()
        press("Issue token")
        expect(page.get_by_role("alert")).to_contain_text("Confirm")
        page.locator("#approveGrant").check()
        press("Issue token")
        expect(page.get_by_role("heading", name="Motion · " + ds[:8], exact=True)).to_be_visible()
        input_field = page.locator("#grantToken")
        expect(input_field).to_have_attribute("type", "password")
        token = input_field.input_value()
        assert token and token not in page.content()
        temp = input_field.element_handle()
        reader = Client(host, bearer=token)
        receipt = reader.get("/runs/" + r["id"])
        assert receipt["counts"]["used"] == 5 and "rows" not in receipt
        reader.get("/storage", expected=403)
        reader.get("/versions/" + version["id"], expected=403)
        press("Reveal token")
        expect(input_field).to_have_attribute("type", "text")
        press("Done")
        expect(page.locator("#removeClient0")).to_be_visible()
        assert temp.evaluate("el=>el.value") == ""
        assert token not in page.content() and all(token not in s for s in urls)
        assert page.evaluate("!localStorage.length&&!sessionStorage.length")
        press("Revoke grant")
        expect(page.locator("#clients")).to_contain_text("No active grants")
        reader.get("/runs/" + r["id"], expected=401)
        page.get_by_role("button", name="Motion · " + ds[:8]).click()
        mode = page.locator("#grantMode")
        expect(mode).to_have_value("results")
        consent = page.locator("#approveGrant")
        consent.check()
        mode.select_option("import")
        expect(consent).not_to_be_checked()
        expect(page.locator("#grantScope")).to_contain_text("65536 upload bytes")
        consent.check()
        page.locator("#repeatGrant").check()
        expect(consent).not_to_be_checked()
        consent.check()
        press("Issue token")
        token = page.locator("#grantToken").input_value()
        writer = Client(host, bearer=token)
        info = writer.get("/session")["client"]
        assert info["datasets"] == [ds] and info["budget"]["jobs"] == 5
        assert info["budget"]["recurring"] and "data:write" in info["grants"]
        assert not any(g.startswith("provider") for g in info["grants"])
        press("Done")
        press("Revoke grant")
        expect(page.locator("#clients")).to_contain_text("No active grants")
        writer.get("/session", expected=401)
        cm = dict(schema, columns=[schema["columns"][0], dict(schema["columns"][1], unit="cm")])
        later = c.fit(c.upload(ds, raw, cm, version["id"]), recipe)
        press("Library")
        page.get_by_text("Filter local studies", exact=True).click()
        page.locator("#format").select_option("json")
        press("Apply filters")
        expect(page.locator("#catalogue")).to_contain_text("No matching")
        page.locator("#format").select_option("csv@1.0.0")
        page.locator("#compatible").select_option("ols1@1.0.0")
        press("Apply filters")
        press("Motion")
        review = page.locator("#reviewV0")
        review.locator("summary").press("Enter")
        expect(review).to_contain_text(later["version"])
        review.locator("summary").press("Enter")
        expect(review.locator("pre")).to_be_empty()
        press("Inspect " + later["id"][:8])
        press("Compare runs")
        page.locator("#reference").select_option(r["id"])
        press("Compare with current")
        expect(page.locator("#difference")).to_contain_text("Measurement units changed")
        expect(page.locator("#difference")).not_to_contain_text("Slope changed")
        expect(page.locator("#difference").get_by_role("slider")).to_have_count(0)
        page.get_by_text("Inspect diagnostic rows", exact=True).click()
        page.locator("#position").fill("3")
        press("Show rows")
        expect(page.locator("#diagnosticRows")).to_contain_text("Showing 3 diagnostic rows")
        page.set_viewport_size({"width": 320, "height": 750})
        fit()
        press("Study history")
        expect(page.locator("#history")).to_contain_text("ols1@1.0.0")
        fit()
        press("Review withdrawal or deletion")
        press("Delete permanently")
        expect(page.get_by_role("alert")).to_contain_text("exact deletion")
        c.upload(ds, raw, schema)
        page.locator("#typedConfirmation").fill("delete dataset and dependent records")
        press("Delete permanently")
        expect(page.get_by_role("alert")).to_contain_text("STALE_PREVIEW")
        assert c.get("/versions/" + version["id"])["id"] == version["id"]
        press("Keep dataset")
        press("Review withdrawal or deletion")
        page.locator("#typedConfirmation").fill("delete dataset and dependent records")
        press("Delete permanently")
        press("Withdrawal test")
        c.get("/runs/" + r["id"], expected=404)
        press("Review withdrawal or deletion")
        page.locator("#consentWithdrawal").check()
        press("Withdraw")
        expect(page.locator("#catalogue")).to_contain_text("No saved datasets")
        ds = c.dataset("Match by sampling key")
        columns = [col("sample", "id"), col("y", "int64", unit="m"), col("note", "text")]
        measure = dict(
            method="profile@1.0.1", columns=["y"], design=dict(kind="unknown", unitKey="sample")
        )
        prefix = "<i>synthetic</i>" + "Ω" * 280

        def observe(rows):
            data = ("sample,y,note\n" + rows).encode()
            return c.fit(c.upload(ds, data, dict(format="csv", columns=columns)), measure)

        prior = observe("a,1," + prefix + "A\nb,2,right\nc,3,last\n")
        current = observe("a,1," + prefix + "B\nc,3,last\nb,2,right\n")
        press("Library")
        press("Match by sampling key")
        press("Inspect " + current["id"][:8])
        press("Compare runs")
        page.locator("#reference").select_option(prior["id"])
        press("Compare with current")
        report = page.locator("#difference")
        expect(report).to_contain_text("3 edits in comparable fields and row positions")
        expect(report).to_contain_text("matched by sample")
        expect(report).to_contain_text("first 256 characters")
        report.get_by_text("Changed positions", exact=True).click()
        expect(report.get_by_text("Row moved", exact=True)).to_have_count(2)
        expect(report.locator("i")).to_have_count(0)
        expect(report).to_contain_text("<i>synthetic</i>")
        fit()
        compare_precision(c, page, press)
        assert not errors
        assert not any("/api/v1/providers/" in s for s in urls)
        page.close()
        print(
            "Owner storage, dry cleanup, temporary grant, revocation, stale delete and withdrawal passed"
        )


if __name__ == "__main__":
    with TemporaryDirectory(prefix="lite-compute-dev-controls-") as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            run(browser, Path(tmp) / "library")
        finally:
            browser.close()
