"""Reopen earlier exact and typed results without rewriting a stored unit."""

# SPDX-License-Identifier: Apache-2.0
import copy
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, service
from domain import col, method_id, preview_error, source
from playwright.sync_api import expect, sync_playwright
from temperature import labels, raw, recipe
from upgrade import again


def run(library, old, current):
    with service(library, executable=old) as (host, code, _):
        c = Client(host, code)
        legacy_typed = source(c, [(1,), (2,)], [col("x", "decimal", unit="(K)")], "Earlier reading")
        norm = c.fit(legacy_typed, dict(method=method_id("norm"), x="x", floatReview=True))
        exact = c.upload(c.dataset("Earlier label"), raw, labels("mixed", "m"))
        study = c.upload(c.dataset("Earlier rate"), raw, labels("m/s", "kg"))
        request = copy.deepcopy(recipe)
        request["where"][0]["unit"] = "m/s"
        previous = c.fit(study, request)
        assert previous["result"]["estimates"]["slope"]["unit"] == "kg/m/s"
        archived = c.export(previous)
    with service(library, False, executable=current) as (host, code, _):
        c = Client(host, code)
        for entry in [legacy_typed, exact, study]:
            assert c.get("/versions/" + entry["id"]) == entry
            assert c.get("/versions/" + entry["id"] + "/records")["items"]
        for run in [norm, previous]:
            assert c.get("/runs/" + run["id"]) == run
        preview_error(c, legacy_typed, "norm", "UNIT", x="x")
        unavailable = c.post("/versions/" + exact["id"] + "/preview", recipe, expected=422)
        assert unavailable["error"]["code"] == "EXACT_SCHEMA"
    with service(library, False, executable=current) as (host, code, _), sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            page = browser.new_page(viewport={"width": 320, "height": 720})
            page.route(
                "**/*", lambda r: r.continue_() if urlsplit(r.request.url).netloc == host else r.abort()
            )
            page.goto("http://" + host + "/")
            page.get_by_label("Owner code").fill(code)
            page.keyboard.press("Enter")
            page.get_by_role("button", name="Earlier rate", exact=True).press("Enter")
            page.locator("#run0").press("Enter")
            expect(page.get_by_role("alert")).to_contain_text("Historical slope label")
            expect(page.get_by_role("alert")).to_contain_text("kg/(m/s)")
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        finally:
            browser.close()
    with service(library, False, executable=current) as (host, code, _):
        c = Client(host, code)
        recomputed = again(c, previous)
        assert recomputed["verification"]["state"] == "different"
        assert "estimates" in recomputed["verification"]["differences"]
        assert recomputed["result"]["estimates"]["slope"]["unit"] == "kg/(m/s)"
        assert recomputed["result"]["hashes"]["core"] == previous["result"]["hashes"]["core"]
        assert c.export(previous) == archived
        assert c.get("/runs/" + previous["id"]) == previous
        assert again(c, recomputed)["verification"]["state"] == "exact match"
    print(
        "Historical readings retained, warning displayed, old labels distinguished and corrected units replayed"
    )


if __name__ == "__main__":
    old, new = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-labels-") as tmp:
        run(Path(tmp) / "library", old, new)
