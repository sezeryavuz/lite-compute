"""Hold a real loopback response across a file, permission or page change."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path

from client import Client, service, sha
from motion import raw, schema
from playwright.sync_api import expect, sync_playwright
from replay_browser import choose, enter, local, narrow


def hold(page, method, suffix):
    page.evaluate(
        """([method,suffix])=>{
      const original=window.fetch;
      let release;
      const ready=new Promise(resolve=>release=resolve);
      document.body.removeAttribute("data-paused");
      window.deliver=release;
      window.fetch=async (...args)=>{
        const response=await original(...args);
        const target=new URL(args[0],location.origin);
        const matches=suffix.endsWith("/*") ?
          target.pathname.startsWith("/api/v1"+suffix.slice(0,-1)) :
          target.pathname.endsWith(suffix);
        if(args[1]?.method===method&&matches){
          window.fetch=original;
          document.body.dataset.paused="yes";
          await ready;
        }
        return response;
      }
    }""",
        [method, suffix],
    )


def ready(page):
    expect(page.locator("body[data-paused=yes]")).to_have_count(1)


def restore(page):
    # Releasing a fetch must finish the original event handler. Await its
    # finally block, even when the old button has left the page.
    page.evaluate("""()=>{
      delete document.body.dataset.restored;
      const observer=new MutationObserver(()=>{
        if(!window.submitted.disabled){
          observer.disconnect();
          document.body.dataset.restored="yes";
        }
      });
      observer.observe(window.submitted,{attributes:true,attributeFilter:["disabled"]});
      window.deliver();
    }""")
    expect(page.locator("body[data-restored=yes]")).to_have_count(1, timeout=20000)


def submit(page, selector):
    node = page.locator(selector)
    expect(node).to_be_enabled()
    node.evaluate("el=>window.submitted=el")
    node.press("Enter")
    assert page.evaluate("window.submitted.disabled")


def fill(page):
    enter(page, "Import a table")
    choose(page.locator("#file"), "one.csv", raw)
    for field, value in (
        ("title", "Local measurements"),
        ("creator", "Synthetic author"),
        ("citation", "Fixture"),
        ("edition", "1"),
        ("license", "CC0-1.0"),
        ("basis", "Demonstration"),
    ):
        page.locator("#" + field).fill(value)
    for grant in ["process", "retain", "confirm"]:
        page.locator("#" + grant).check()


def change(page, what):
    if what == "file":
        choose(page.locator("#file"), "two.csv", raw.replace(b"4,8", b"4,9"))
    if what == "reader":
        page.locator("#reader").select_option("tsv")
    if what == "permission":
        page.locator("#confirm").uncheck()
    if what == "edition":
        page.locator("#edition").fill("2")
        page.locator("#edition").fill("1")
    if what == "share":
        page.locator("#shareRows").check()
    if what == "drop":
        page.locator("#drop").evaluate("""el=>{
          const transfer=new DataTransfer();
          transfer.items.add(new File(["reading\\n42\\n"],"three.csv",{type:"text/csv"}));
          el.dispatchEvent(new DragEvent("drop",{bubbles:true,dataTransfer:transfer}));
        }""")
    if what == "leave":
        enter(page, "Library")
        expect(page.locator("#import")).to_be_visible()


def attempt(page, seen, phase, what):
    seen.clear()
    if phase == "capacity":
        hold(page, "GET", "/storage")
    fill(page)
    if phase == "metadata":
        hold(page, "POST", "/datasets")
    if phase == "hash":
        page.evaluate("""()=>{
          const read=Blob.prototype.arrayBuffer;
          let release;
          const ready=new Promise(resolve=>release=resolve);
          window.deliver=release;
          document.body.removeAttribute("data-paused");
          Blob.prototype.arrayBuffer=async function(){
            Blob.prototype.arrayBuffer=read;
            const data=await read.call(this);
            document.body.dataset.paused="yes";
            await ready;
            return data;
          };
        }""")
    submit(page, "#review")
    ready(page)
    change(page, what)
    restore(page)
    sent = [path for method, path in seen if method == "POST"]
    assert not any(path.endswith("/drafts") for path in sent), (phase, what, "superseded file uploaded")
    assert len(sent) == (1 if phase == "metadata" else 0), (phase, what, "unexpected metadata")
    if what != "leave":
        expect(page.locator("#confirm")).not_to_be_checked()
        expect(page.get_by_role("alert")).to_contain_text("Import choices changed")
        if phase == "metadata":
            expect(page.get_by_role("alert")).to_contain_text("empty dataset")
        narrow(page)
        enter(page, "Library")
    else:
        expect(page.locator("#import")).to_be_visible()
        expect(page.get_by_role("alert")).to_have_count(0)


def in_flight(page, c, seen):
    # This dataset was created over REST with no tags. Its version
    # form omits metadata fields and must inherit the original rights.
    d = c.dataset("Retained source")
    v = c.upload(d, raw, schema)
    assert next(study for study in c.get("/datasets")["items"] if study["id"] == d)["tags"] == []
    enter(page, "Library")
    enter(page, "Retained source")
    enter(page, "New version")
    expect(page.locator("#tags")).to_have_count(0)
    change(page, "file")
    page.locator("#confirm").check()
    seen.clear()
    hold(page, "POST", "/drafts")
    submit(page, "#review")
    ready(page)
    change(page, "permission")
    restore(page)
    expect(page.get_by_role("alert")).to_contain_text("original upload was already sent")
    assert [path for method, path in seen if method == "POST"] == ["/api/v1/datasets/" + d + "/drafts"]
    assert not any(path.endswith("/inspect") for method, path in seen)
    drafts = c.get("/datasets/" + d + "/drafts")["items"]
    (draft,) = drafts
    item = c.get("/drafts/" + draft["id"])
    assert item["parent"] == v["id"] and item["raw"]["sha256"] == sha(raw.replace(b"4,8", b"4,9"))
    assert c.get("/versions/" + v["id"]) == v
    narrow(page)
    print("Already sent draft identified with original parent and no automatic inspection")


def run(browser, path):
    with service(path) as (host, code, _):
        c = Client(host, code)
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        for what in ("permission", "reader", "edition", "file", "drop", "share", "leave"):
            attempt(page, seen, "capacity", what)
        assert not c.get("/datasets")["items"]
        for phase in ("metadata", "hash"):
            for what in ("permission", "file", "leave"):
                attempt(page, seen, phase, what)
        empty = c.get("/datasets")["items"]
        assert len(empty) == 3
        for study in empty:
            assert not c.get("/datasets/" + study["id"] + "/drafts")["items"]
        fill(page)
        change(page, "file")
        expect(page.locator("#confirm")).not_to_be_checked()
        page.locator("#confirm").check()
        enter(page, "Create and inspect draft")
        expect(page.locator("#col0-unit")).to_be_visible()
        expect(page.locator("main")).to_contain_text("distance")
        assert sum(method == "POST" and url.endswith("/drafts") for method, url in seen) == 1
        narrow(page)
        in_flight(page, c, seen)
        page.context.close()
        assert not errors, errors
        print("Thirteen superseded imports stopped. One reviewed replacement reached the library.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-consent-") as root, sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-background-networking", "--disable-component-update"],
        )
        try:
            run(browser, Path(root) / "library")
        finally:
            browser.close()
