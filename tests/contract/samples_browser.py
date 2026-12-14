"""Only known synthetic bytes may be downloaded or proposed under sample rights."""

# SPDX-License-Identifier: Apache-2.0
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from client import service, sha
from models import factorial
from motion import raw, vectors
from playwright.sync_api import expect, sync_playwright
from transform import assay


def sample_files():
    generated = "".join(factorial()).encode()
    assert sha(generated) == "84f62681ec79d040beb414578fcc10311ead966ba3994a5d1d8985b7fc053162"
    assert sha(assay) == "145a705ace34566f54c65894f79a61f74e6dfd21bd4160f5ff16068e5e3fbbe4"
    assert sha(raw) == vectors["raw"][0] and sha(raw.replace(b"4,8", b"4,9")) == vectors["raw"][1]
    return {"Motion": raw, "Assay": assay, "Factorial": generated}


def download(page, name, expected):
    button = page.get_by_role("button", name="Download sample CSV", exact=True)
    expect(button).to_be_visible()
    page.locator("summary", has_text="Verify " + name + ".csv").press("Enter")
    expect(page.locator("#sampleDigest")).to_be_visible()
    expect(page.locator("#sampleDigest")).to_have_text(sha(expected))
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    with page.expect_download() as saved:
        button.press("Enter")
    assert saved.value.suggested_filename == name + ".csv"
    assert saved.value.path().read_bytes() == expected
    expect(page.locator("#sampleStatus")).to_contain_text("Check your browser")
    expect(page.get_by_role("button", name="Confirm rights and validate")).to_be_enabled()


def run():
    files = sample_files()
    with TemporaryDirectory(prefix="lite-compute-dev-samples-") as tmp, sync_playwright() as pw:
        root = Path(tmp)
        browser = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            with service(root / "library") as (host, code, _):
                context = browser.new_context(
                    viewport={"width": 320, "height": 740}, accept_downloads=True
                )
                page = context.new_page()
                page.set_default_timeout(15000)
                unexpected, writes, errors = [], [], []
                broken = None

                def local(route):
                    req = route.request
                    u = urlsplit(req.url)
                    if u.netloc != host or u.path.startswith("/api/v1/providers") or u.path == "/other":
                        unexpected.append(req.method)
                        return route.abort()
                    if req.method != "GET" and u.path != "/api/v1/session":
                        writes.append(req.method)
                    if broken and u.path.startswith("/examples/"):
                        return route.fulfill(**broken)
                    return route.continue_()

                context.route("**/*", local)
                page.on("pageerror", lambda err: errors.append(err.name))
                page.goto("http://" + host + "/")
                page.get_by_label("Owner code").fill(code)
                page.keyboard.press("Enter")

                def press(name):
                    page.get_by_role("button", name=name, exact=True).press("Enter")

                def choose(name):
                    press("Open " + name + " sample")

                def rejected():
                    alert = page.get_by_role("alert")
                    expect(alert).to_contain_text("could not be verified")
                    expect(alert).to_be_focused()
                    assert page.locator("#review,#sampleCSV").count() == 0
                    assert "unexpected synthetic text" not in page.content()

                expect(page.locator("#catalogue")).to_contain_text("No saved datasets")
                for n, broken in [
                    ("Motion", dict(status=200, body=raw.replace(b"4,8", b"4,7"))),
                    ("Assay", dict(status=404, body="unexpected synthetic text")),
                    ("Motion", dict(status=200, body=raw[:-1])),
                    ("Assay", dict(status=200, body=assay + b" " * 65536)),
                    ("Motion", dict(status=302, headers={"Location": "/other"})),
                ]:
                    choose(n)
                    rejected()
                broken = None
                page.evaluate(
                    "window.originalFactorial = factorial; factorial = () => new Uint8Array([0])"
                )
                choose("Factorial")
                rejected()
                page.evaluate("factorial = window.originalFactorial")
                for n, data in files.items():
                    choose(n)
                    download(page, n.lower(), data)
                    press("Library")
                    expect(page.locator("#catalogue")).to_contain_text("No saved datasets")
                assert not unexpected and not writes and not errors
                page.set_viewport_size({"width": 1180, "height": 900})
                choose("Motion")
                press("Confirm rights and validate")
                press("Freeze version")
                page.get_by_label("Missing required values").select_option("complete_pairs")
                press("Preview selection")
                press("Run analysis")
                press("Correct record 5")
                download(page, "motion-corrected", raw.replace(b"4,8", b"4,9"))
                assert not unexpected and not errors
                context.close()
        finally:
            browser.close()
    print(
        "Four exact sample downloads, six altered sources blocked, no network destination or implicit import"
    )


if __name__ == "__main__":
    run()
