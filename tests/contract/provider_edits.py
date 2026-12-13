"""Hold back real local responses while another settings control has focus."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path

from client import Client, service
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow

profile = "/settings/providers"
pool = "metadataAttempts24h"


def run(browser, data):
    with service(data, extra=["--simulate-providers"]) as (host, code, _):
        c = Client(host, code)
        errors, seen = [], []
        page = local(browser, c, errors, seen)

        def at(name):
            return page.locator("#" + name)

        def press(name):
            control = at(name)
            expect(control).to_be_visible()
            expect(control).to_be_enabled()
            control.press("Enter")

        def hold(endpoint):
            page.evaluate(
                """suffix => {
              const original=window.fetch;
              let release;
              const wait=new Promise(resolve=>release=resolve);
              delete document.body.dataset.waiting;
              window.release=release;
              window.fetch=async (...args)=>{
                const response=await original(...args);
                if(String(args[0]).endsWith('/zenodo/'+suffix)){
                  window.fetch=original;
                  document.body.dataset.waiting=suffix;
                  await wait;
                }
                return response;
              };
            }""",
                endpoint,
            )

        field = at("pref-" + pool)

        def frozen():
            expect(page.locator("body[data-waiting]")).to_have_count(1)
            for name in ("reset", "apply", "refreshBudget", "pref-" + pool):
                assert at(name).is_disabled(), name + " is available before the response"
            narrow(page)
            page.evaluate("window.release()")

        press("settings")
        press("connect")
        expect(at("disconnect")).to_be_visible()
        initial = c.get(profile)
        change = page.get_by_text("Change preferences", exact=True)
        change.click()
        field.fill("60")
        hold("limits")
        press("apply")
        frozen()
        expect(at("limitStatus")).to_have_text("Limits saved. Previous usage still counts.")
        expect(at("limitStatus")).to_be_focused()
        expect(at("providers")).to_contain_text("40 of 40")
        current = c.get(profile)
        assert current["requested"][pool] == 60 and current["effective"][pool] == 40
        change.click()
        expect(field).to_have_value("60")
        hold("reset")
        press("reset")
        frozen()
        expect(at("resetYes")).to_be_enabled()
        expect(at("resetPreview").locator("p").first).to_be_focused()
        assert c.get(profile)["revision"] == current["revision"]
        field.fill("4")
        expect(at("resetYes")).to_have_count(0)
        expect(at("limitStatus")).to_have_text("")
        assert c.get(profile)["revision"] == current["revision"]
        press("reset")
        expect(at("resetYes")).to_be_visible()
        hold("reset")
        press("resetYes")
        frozen()
        expect(at("limitStatus")).to_have_text(
            "Defaults restored and provider disconnected. Previous usage still counts."
        )
        expect(at("connect")).to_be_visible()
        after = c.get(profile)
        assert after["requested"] == initial["requested"] and after["usage"] == initial["usage"]
        # A stale page must become editable again after a rejected write.
        change.click()
        profile_state, headers = c.call("GET", profile)
        applied = dict(profile_state["requested"], metadataAttempts24h=10)
        c.call("PUT", profile + "/zenodo/limits", applied, match=headers["ETag"])
        field.fill("7")
        press("apply")
        expect(page.get_by_role("alert")).to_be_visible()
        expect(at("limitStatus")).to_have_text("")
        expect(field).to_be_editable()
        expect(at("reset")).to_be_enabled()
        press("reset")
        expect(page.get_by_role("alert")).to_contain_text("Settings changed")
        expect(at("resetYes")).to_have_count(0)
        assert c.get(profile)["requested"] == applied
        press("refreshBudget")
        expect(at("budgetFigures")).to_contain_text("10 of 10")
        # A response may be successful yet already superseded by another tab.
        change.click()
        field.fill("9")
        hold("limits")
        press("apply")
        expect(page.locator("body[data-waiting]")).to_have_count(1)
        interim, headers = c.call("GET", profile)
        assert interim["requested"][pool] == 9
        applied[pool] = 8
        c.call("PUT", profile + "/zenodo/limits", applied, match=headers["ETag"])
        page.evaluate("window.release()")
        expect(at("limitStatus")).to_have_text("Settings changed again. Review the current limits.")
        expect(at("budgetFigures")).to_contain_text("8 of 8")
        narrow(page)
        assert not errors and not any(path.startswith("/api/v1/providers/") for _, path in seen)
        page.context.close()
    print("Delayed save, reset preview, edit, disconnect and concurrent owner change passed offline")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-edits-") as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome", args=["--disable-background-networking", "--disable-component-update"]
        )
        try:
            run(browser, Path(tmp) / "library")
        finally:
            browser.close()
