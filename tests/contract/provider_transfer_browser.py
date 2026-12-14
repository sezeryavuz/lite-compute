"""From search to a verified local study with data from the simulated adapter."""

# SPDX-License-Identifier: Apache-2.0
import json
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


def receipt_on_screen(page, digest=None):
    receipt = at(page, "transferEvidence")
    heading = receipt.locator("summary")
    expect(heading).to_have_text("File receipt · example.csv")
    heading.press("Enter")
    expect(receipt.locator("dl")).to_be_visible()
    values = receipt.locator("dd").all_text_contents()
    assert values[:5] == ["1", "10.0000/example.1", "example.csv", "sha256:" + sha(sample), sha(sample)]
    if digest:
        assert values[5] == digest
    assert len(values) == 6 and len(values[5]) == 64
    assert receipt.locator("a").count() == 0
    narrow(page)
    heading.press("Enter")
    expect(receipt.locator("dl")).not_to_be_visible()


def optional_contact(browser):
    with simulation(browser) as (c, page, seen):
        marker = "public-check@example.invalid"
        requests = []
        page.on("request", lambda r: requests.append((r.url, r.post_data or "")))
        at(page, "term").fill("Café  sample 12")
        page.get_by_text("Optional public contact", exact=True).press("Enter")
        at(page, "contact").fill(marker)
        at(page, "identify").check()
        press(page, "find")
        expect(at(page, "confirmRemote")).to_contain_text("public contact you approved")
        expect(at(page, "contact")).to_have_value("")
        expect(at(page, "identify")).not_to_be_checked()
        assert not sends(seen) and marker not in page.content()
        path = at(page, "confirmRemote").locator("code").text_content()
        assert (
            path
            == "/api/records?access_right=open&page=1&q=%22Caf%C3%A9%22+%22sample%22+%2212%22&size=10"
        )
        send(c, page, "search")
        expect(at(page, "hits")).to_contain_text("Page 1")
        press(page, "next")
        expect(at(page, "send")).to_have_text("Confirm search")
        expect(at(page, "confirmRemote")).not_to_contain_text("public contact you approved")
        send(c, page, "search")
        expect(at(page, "hits")).to_contain_text("Page 2")
        assert len(sends(seen)) == 2 and marker not in page.content()
        assert all(marker not in url for url, _ in requests)
        for operation in ("previews", "searches"):
            bodies = [body for url, body in requests if url.endswith("/" + operation)]
            assert len(bodies) == 2 and marker in bodies[0] and marker not in bodies[1]
        assert page.evaluate("localStorage.length + sessionStorage.length") == 0
        assert c.get(profile)["usage"]["metadata"] == 2
        print("Multiword search and a page-specific public contact stayed out of URLs and storage")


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
        receipt_on_screen(page)
        at(page, "col1-unit").fill("1")
        at(page, "acceptSchema").check()
        press(page, "fullCheck")
        expect(at(page, "freeze")).to_be_visible(timeout=16000)
        receipt_on_screen(page)
        press(page, "freeze")
        expect(at(page, "method")).to_have_value("profile@1.0.1")
        expect(at(page, "population")).to_contain_text("001")
        receipt_on_screen(page)
        press(page, "preview")
        press(page, "run")
        expect(at(page, "verify")).to_be_visible(timeout=30000)
        receipt_on_screen(page)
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
        receipt_on_screen(page, origin["metadataDigest"])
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


def altered_previews(browser):
    with simulation(browser) as (c, page, seen):
        at(page, "recordNumber").fill("1")
        changes = (
            lambda p: p["action"].update(recordId="2"),
            lambda p: p.update(destination="zenodo.org"),
            lambda p: p.update(access="synthetic session token"),
            lambda p: p.update(path="/api/records/2"),
            lambda p: p.update(contactIncluded=True),
            lambda p: p.update(fileTransfers=1),
            lambda p: p.update(metadataAttempts=0),
            lambda p: p.update(confirmation=""),
            lambda p: p.update(unknown="withheld"),
            lambda p: p.update(deadlineSeconds="unlimited"),
            lambda p: p.update(expires=0),
            lambda p: p.update(earliestMs=-1),
            lambda p: p.update(searchRemaining=5),
            lambda p: p["capacity"]["metadata"].update(remaining="<em>100</em>"),
            lambda p: p["capacity"]["transfers"].update(remaining=3),
            lambda p: p["capacity"]["bytes"].update(reserved=1),
            lambda p: p["capacity"]["paceMs"].update(effective=0),
            lambda p: p["capacity"].pop("concurrency"),
        )
        for change in changes:

            def alter(route):
                response = route.fetch(max_redirects=0)
                assert response.status == 200
                value = response.json()
                change(value)
                route.fulfill(json=value)

            page.route("**/providers/zenodo/previews", alter, times=1)
            press(page, "lookup")
            expect(page.get_by_role("alert")).to_contain_text("does not match")
            expect(at(page, "send")).to_have_count(0)
        assert not sends(seen) and c.get(profile)["usage"]["metadata"] == 0
        print(len(changes), "changed previews withheld without a dispatch")


def metadata_digest(record):
    canonical = json.dumps(
        {**record, "metadataDigest": ""}, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )
    return sha(canonical.encode())


def changed_replies(browser):
    with simulation(browser) as (c, page, seen):
        originals = {}
        for op, endpoint in (("lookup", "records/1"), ("test", "tests"), ("search", "searches")):
            if op == "lookup":
                at(page, "recordNumber").fill("1")
            elif op == "search":
                at(page, "term").fill("sample")
            press(page, "find" if op == "search" else op)

            def change(route):
                # The replay client lacks Chromium's same-origin fetch metadata.
                headers = {**route.request.headers, "origin": "http://" + c.host}
                response = route.fetch(headers=headers, max_redirects=0)
                assert response.status == 200, response.status
                value = response.json()
                originals[op] = response.json()
                if op == "lookup":
                    record = value["record"]
                    assert metadata_digest(record) == record["metadataDigest"]
                    record.update(recordId="2")
                    record.update(metadataDigest=metadata_digest(record))
                elif op == "test":
                    value["reachable"] = False
                else:
                    value["page"] += 1
                route.fulfill(json=value)

            page.route("**/zenodo/" + endpoint, change, times=1)
            send(c, page, op)
            expect(page.get_by_role("alert")).to_contain_text("does not match")
            expect(at(page, "hits")).to_be_empty()
            expect(at(page, "send")).to_have_count(0)
            expect(at(page, "acquire")).to_have_count(0)

        # Use the real response with valid digests for malformed fields. Digest
        # verification alone cannot establish that an attachment is reviewable.
        example = originals["lookup"]["record"]
        assert metadata_digest(example) == example["metadataDigest"]

        def check(op, data, expected=False, *, status=200, **overrides):
            options = dict(lookup=dict(recordId="1"), search=dict(page=1, size=10), test={})
            action = {**options[op], "operation": op, **overrides}
            accepted = page.evaluate(
                "([reply,action])=>providerReplyMatches(reply,action)",
                [dict(status=status, data=data), action],
            )
            assert accepted is expected, op

        for op, data in originals.items():
            check(op, data, True)
            check(op, data, status=202)
            check(op, dict(data, contact="withheld"))
            check(op, dict(data, budget=None))
            check(op, dict(data, budget=dict(data["budget"], payable=1)))
        check("test", dict(originals["test"], credentialVerified=True))
        result = originals["search"]
        check("search", dict(result, results=[]), True)
        check("search", dict(result, results=[example, example]))
        check("search", dict(result, results=[example] * 11))
        check("search", dict(result, nextPage=3))
        check("search", dict(result, providerRemaining="unlimited"))
        check("search", dict(result, cacheAgeSeconds=1))
        check("search", dict(result, searchId="wrong"))
        check("search", dict(result, page=2, nextPage=3), page=2, searchId="A" * 26)
        check("search", dict(result, page=100, nextPage=101), page=100, searchId=result["searchId"])
        lookup = originals["lookup"]
        check("lookup", dict(lookup, record=dict(example, title="Unverified")))
        item = example["files"][0]
        for field in (
            dict(license=""),
            dict(versionDoi="concept"),
            dict(title=" "),
            dict(title="\u0000"),
            dict(title="é" * 257),
            dict(title="a@b"),
            dict(files=[]),
            dict(files=[item, item]),
            dict(files=[dict(item, key=f"d{i}.csv") for i in range(101)]),
            *(
                dict(files=[dict(item, **override)])
                for override in (
                    dict(key="../example.csv"),
                    dict(key="x.xlsx"),
                    dict(size=0),
                    dict(size=128 * 2**20 + 1),
                    dict(checksum="md5:0"),
                    dict(url="withheld"),
                )
            ),
        ):
            changed = {**example, **field}
            changed.update(metadataDigest=metadata_digest(changed))
            check("lookup", dict(lookup, record=changed))
        edge = dict(
            example, title="é" * 256, files=[dict(item, checksum="md5:" + "f" * 32, size=128 * 2**20)]
        )
        edge.update(metadataDigest=metadata_digest(edge))
        check("lookup", dict(lookup, record=edge), True)
        usage = c.get(profile)["usage"]
        assert usage["metadata"] == 3 and usage["transfers"] == 0
        assert not sends(seen) and c.get("/datasets")["items"] == []
        print("Changed lookup, test and page withheld. Three charged attempts, no follow-up")


def connection_changes(browser):
    with simulation(browser) as (c, page, seen):
        # Change sessions between the real search response and the owner's
        # refreshed status. The old file choices must not survive.
        def disconnect(route):
            response = route.fetch(max_redirects=0)
            assert response.status == 200
            c.post(profile + "/zenodo/disconnect")
            route.fulfill(response=response)

        at(page, "term").fill("sample")
        press(page, "find")
        page.route("**/zenodo/searches", disconnect, times=1)
        send(c, page, "search")
        expect(at(page, "connect")).to_be_enabled()
        expect(page.get_by_role("alert")).to_contain_text("Settings changed")
        expect(at(page, "hits")).to_be_empty()
        assert c.get(profile)["usage"]["metadata"] == 1 and not sends(seen)
        print("An earlier search offered no file choices after disconnection")


def malformed_limits(browser):
    with simulation(browser) as (c, page, seen):
        for change in (
            lambda p: p.update(payable=1),
            lambda p: p.update(currency="other"),
            lambda p: p.update(simulated="false"),
            lambda p: p["requested"].update(unknown=10),
            lambda p: p["effective"].update(metadataAttempts24h=50),
            lambda p: p["localRemaining"].update(metadata="<b>100</b>"),
            lambda p: p["usage"].update(reservedBytes=-1),
            lambda p: p["capacity"]["metadata"].update(remaining=50),
            lambda p: p.update(handle="../other", credential=True),
        ):

            def alter(route):
                response = route.fetch(max_redirects=0)
                assert response.status == 200
                value = response.json()
                change(value)
                route.fulfill(headers={"ETag": response.headers["etag"]}, json=value)

            page.route("**/settings/providers", alter, times=1)
            press(page, "refreshBudget")
            expect(at(page, "providers")).to_contain_text("Check the local provider settings")
            expect(at(page, "providers").locator("b")).to_have_count(0)
            expect(page.locator("#secret, #find, #test, #connect, #send")).to_have_count(0)
            expect(at(page, "disconnect")).to_be_enabled()
            press(page, "refreshBudget")
            expect(at(page, "find")).to_be_enabled()
        assert not sends(seen) and c.get(profile)["usage"]["metadata"] == 0
        print("Nine malformed settings snapshots blocked previews and retained local disconnect")


def changed_rights(browser):
    with simulation(browser) as (c, page, seen):
        review(c, page)

        def modify(route):
            response = route.fetch(max_redirects=0)
            assert response.status == 201
            dataset = response.json()
            assert dataset["rights"]["originals"] is False
            dataset["rights"]["originals"] = True
            route.fulfill(status=201, json=dataset)

        page.route("**/api/v1/datasets", modify, times=1)
        press(page, "acquire")
        expect(at(page, "destination")).to_contain_text("Check Library")
        expect(page.locator("#acquire,#send")).to_have_count(0)
        stored = c.get("/datasets")["items"]
        assert len(stored) == 1 and stored[0]["rights"]["originals"] is False
        assert len(sends(seen)) == 1
        print("Changed destination permissions blocked a new file confirmation")


def changed_receipt(browser):
    with simulation(browser) as (c, page, seen):
        # The one-shot response replacement takes precedence over the local
        # route guard. Count the browser's request events independently.
        transfers = []
        page.on(
            "request", lambda req: transfers.append(req.url) if req.url.endswith("/fetches") else None
        )
        review(c, page)
        press(page, "acquire")
        receipts = []

        def change(route):
            response = route.fetch(max_redirects=0)
            assert response.status == 202
            record = response.json()
            receipts.append(dict(data=response.json(), status=202, location=response.headers["location"]))
            record["origin"]["fileKey"] = "changed.csv"
            route.fulfill(status=202, headers={"Location": response.headers["location"]}, json=record)

        page.route("**/api/v1/datasets/*/fetches", change, times=1)
        send(c, page, "file")
        expect(page.get_by_role("alert")).to_contain_text("Check the saved drafts", timeout=16000)
        expect(page.locator("#send,#acquire,#columnChoices")).to_have_count(0)
        assert not any(p.endswith("/inspect") for _, p in seen)
        assert len(receipts) == 1 and c.get(profile)["usage"]["transfers"] == 1
        receipt = receipts[0]
        draft = receipt["data"]
        assert c.get("/drafts/" + draft["id"])["origin"] == draft["origin"]
        assert draft["origin"]["fileKey"] == "example.csv"
        expected = dict(
            operation="file",
            dataset=draft["dataset"],
            versionDoi="10.0000/example.1",
            recordId="1",
            metadataDigest=draft["origin"]["metadataDigest"],
            file=dict(size=len(sample), key="example.csv", checksum="sha256:" + sha(sample)),
        )
        rejected = page.evaluate(
            """([reply, action])=>{
          if(!transferMatches(reply,action))throw Error("Original file rejected");
          const changes=[
            x=>x.status=201,
            x=>x.location+="-other",
            x=>x.data.dataset=x.data.id,
            x=>x.data.parent=x.data.id,
            x=>x.data.raw.bytes++,
            x=>x.data.raw.sha256="0".repeat(64),
            x=>x.data.origin.recordId="2",
            x=>x.data.origin.versionDoi+="2",
            x=>x.data.origin.checksum+="0",
            x=>x.data.origin.metadataDigest="f".repeat(64),
            x=>x.data.origin.fileKey="elsewhere.csv"
          ];
          for(const change of changes){
            const wrong=structuredClone(reply);
            change(wrong);
            if(transferMatches(wrong,action))throw Error("Different draft accepted");
          }
          const both=structuredClone([reply,action]);
          both[0].data.origin.checksum=both[1].file.checksum="md5:"+"a".repeat(32);
          if(!transferMatches(...both))throw Error("Transfer checksum rejected");
          both[0].data.raw.sha256="a".repeat(32);
          if(transferMatches(...both))throw Error("Missing SHA-256 accepted");
          return changes.length+1;
        }""",
            [receipt, expected],
        )
        assert rejected == 12
        assert len(c.get("/datasets")["items"]) == 1
        debits = c.get(profile)["usage"]
        dispatched = sends(seen)
        assert len(dispatched) == 1 and dispatched[0].endswith("/records/1")
        assert len(transfers) == 1
        press(page, "transferHistory")
        press(page, "draft0")
        expect(at(page, "resumeReader")).to_have_value("csv")
        receipt_on_screen(page, draft["origin"]["metadataDigest"])
        press(page, "inspectAgain")
        expect(at(page, "col0-type")).to_have_value("id", timeout=16000)
        receipt_on_screen(page, draft["origin"]["metadataDigest"])
        assert sends(seen) == dispatched and len(transfers) == 1
        assert c.get(profile)["usage"] == debits
        print("Recovered the saved record with no new dispatch")
        print("Changed file response withheld.", rejected, "receipt substitutions refused")


if __name__ == "__main__":
    with sync_playwright() as pw:
        chromium = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            optional_contact(chromium)
            journey(chromium)
            edits(chromium)
            overlap(chromium)
            altered_previews(chromium)
            changed_replies(chromium)
            connection_changes(chromium)
            malformed_limits(chromium)
            changed_rights(chromium)
            changed_receipt(chromium)
        finally:
            chromium.close()
