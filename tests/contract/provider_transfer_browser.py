"""From search to a verified local study with data from the simulated adapter."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

from client import Client, service, sha
from playwright.sync_api import expect, sync_playwright
from replay_browser import local, narrow

profile = "/settings/providers"
sample = b"key,reading\n001,8\n002,9\n"


def at(page, name):
    return page.locator("#" + name)


def press(page, name):
    control = at(page, name)
    expect(control).to_be_visible(timeout=30000 if name == "verify" else 16000)
    expect(control).to_be_enabled()
    control.press("Enter")


@contextmanager
def simulation(browser):
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-transfer-") as temp,
        service(Path(temp) / "library", extra=["--simulate-providers"]) as (host, code, _),
    ):
        c = Client(host, code)
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        try:
            press(page, "settings")
            press(page, "connect")
            expect(at(page, "find")).to_be_enabled()
            assert c.get(profile)["simulated"] is True and not sends(seen)
            yield c, page, seen
            narrow(page)
            assert not errors
        finally:
            page.close()


def sends(seen):
    return [p for _, p in seen if p.endswith(("/fetches", "/searches", "/records/1", "/tests"))]


def send(c, page, op):
    expect(at(page, "send")).to_have_text("Confirm " + op)
    budget = c.get(profile)
    pause = budget["earliestMs"][op] - budget["nowMs"]
    assert pause <= 3000
    if pause > 0:
        time.sleep(pause / 1000 + 0.03)
    press(page, "send")


def review(c, page, *, direct=True):
    if direct:
        at(page, "recordNumber").fill("1")
        press(page, "lookup")
    else:
        press(page, "lookup0")
    send(c, page, "lookup")
    expect(at(page, "hits")).to_contain_text("Selected version")
    press(page, "hit-0-0")
    expect(at(page, "edition")).to_have_value("10.0000/example.1")
    at(page, "creator").fill("Synthetic author")
    at(page, "basis").fill("Synthetic study permission")
    for name in ("process", "retain", "confirm", "agree"):
        at(page, name).check()


def journey(browser):
    with simulation(browser) as (c, page, seen):
        at(page, "term").fill("synthetic")
        press(page, "find")
        expect(at(page, "send")).to_have_text("Confirm search")
        assert not sends(seen)
        send(c, page, "search")
        expect(at(page, "hits")).to_contain_text("Page 1")
        press(page, "next")
        expect(at(page, "confirmRemote")).to_contain_text("3 attempts for this search")
        assert len(sends(seen)) == 1
        send(c, page, "search")
        expect(at(page, "hits")).to_contain_text("Page 2")
        review(c, page, direct=False)
        assert len(sends(seen)) == 3
        press(page, "acquire")
        expect(at(page, "send")).to_have_text("Confirm file")
        expect(at(page, "confirmRemote")).to_contain_text("1 attempt for this search")
        assert len(sends(seen)) == 3
        assert c.get(profile)["usage"]["transfers"] == 0
        narrow(page)
        send(c, page, "file")
        expect(at(page, "col0-type")).to_have_value("id", timeout=16000)
        at(page, "col1-unit").fill("1")
        at(page, "acceptSchema").check()
        press(page, "fullCheck")
        press(page, "freeze")
        expect(at(page, "method")).to_have_value("profile@1.0.1")
        expect(at(page, "population")).to_contain_text("001")
        press(page, "preview")
        press(page, "run")
        press(page, "verify")
        press(page, "localReplay")
        expect(page.locator("main")).to_contain_text("Fresh replay · exact match", timeout=30000)
        assert len(sends(seen)) == 4 and sends(seen)[-1].endswith("/fetches")
        datasets = c.get("/datasets")["items"]
        assert len(datasets) == 1
        dataset = datasets[0]["id"]
        versions = c.get("/datasets/" + dataset + "/versions")["items"]
        assert len(versions) == 1
        v = c.get("/versions/" + versions[0]["id"])
        assert v["table"]["sample"] == [["001", "8"], ["002", "9"]]
        assert v["raw"]["sha256"] == sha(sample)
        origin = v["origin"]
        assert origin["checksum"] == "sha256:" + sha(sample)
        assert (origin["recordId"], origin["versionDoi"]) == ("1", "10.0000/example.1")
        assert len(c.get("/runs?dataset=" + dataset)["items"]) == 2
        ledger = c.get(profile)
        assert ledger["usage"]["metadata"] == 4 and ledger["usage"]["transfers"] == 1
        assert ledger["usage"]["bytes"] == len(sample) and ledger["payable"] == 0
        print("Search, page, lookup, fresh check, one file, two preserved codes and exact replay")


def edits(browser):
    with simulation(browser) as (c, page, seen):
        review(c, page)
        for change in ("citation", "audience", "shareRows", "sourceTitle", "expires"):
            field = at(page, change)
            if change == "shareRows":
                field.check()
            elif change == "expires":
                field.fill("2098-05-01T05:00")
            else:
                field.fill("Revised " + change)
            for name in ("confirm", "agree"):
                assert not at(page, name).is_checked(), (change, name)
            press(page, "acquire")
            expect(page.get_by_role("alert")).to_contain_text("rights")
            assert not any(p.endswith("/datasets") and m == "POST" for m, p in seen)
            at(page, "confirm").check()
            at(page, "agree").check()
        assert len(sends(seen)) == 1
        print("Five edits revoked both approvals before creating a destination")


def overlap(browser):
    with simulation(browser) as (c, page, seen):
        review(c, page)
        page.evaluate("""() => {
          const original=window.fetch;
          let done;
          const wait=new Promise(resolve=>done=resolve);
          window.finishDestination=done;
          window.fetch=async (...args)=>{
            const response=await original(...args);
            if(String(args[0])==='/api/v1/datasets' && args[1].method==='POST'){
              window.fetch=original;
              document.body.dataset.held='yes';
              await wait;
            }
            return response;
          };
        }""")
        press(page, "acquire")
        expect(page.locator("body[data-held]")).to_have_count(1)
        press(page, "test")
        expect(at(page, "send")).to_have_text("Confirm test")
        page.evaluate("finishDestination()")
        expect(at(page, "acquire")).to_be_enabled()
        assert at(page, "send").inner_text() == "Confirm test"
        assert len(sends(seen)) == 1
        press(page, "discardPreview")
        press(page, "acquire")
        expect(at(page, "send")).to_have_text("Confirm file")
        assert len(c.get("/datasets")["items"]) == 1 and len(sends(seen)) == 1
        print("Late destination preserved a newer review and reused the saved permissions")


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            journey(chromium)
            edits(chromium)
            overlap(chromium)
        finally:
            chromium.close()
