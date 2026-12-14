"""Review a single file receipt and carry the evidence across offline installations."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from copy import deepcopy
from pathlib import Path

from client import Client, service, sha
from playwright.sync_api import expect, sync_playwright
from provider_access import profile, zen
from provider_metadata import acquire, spec
from provider_sharing import policy, recipe, sample
from provider_transfer_browser import at, press, receipt_on_screen, sends
from replay import encode
from replay_browser import choose, enter, local, narrow


def changed_review(page, origin):
    entry = dict(source=1, bytes=len(sample), sha256=sha(sample), origin=origin)
    changes = (
        lambda m: m.update(fileReceipts=[entry]),
        lambda m: m.pop("fileReceipts"),
        lambda m: m.update(fileReceipts=[dict(entry, bytes=len(sample) + 1)]),
        lambda m: m["fileReceipts"][0]["origin"].update(recordId="778"),
        lambda m: m["fileReceipts"][0]["origin"].update(fileKey="../another.csv"),
        lambda m: m.update(mode="full"),
        lambda m: m.update(audience="unreviewed"),
        lambda m: m.update(format="incompatible"),
    )
    for i, change in enumerate(changes):
        at(page, "includeReceipts").set_checked(i != 0)

        def alter(route):
            response = route.fetch(max_redirects=0)
            assert response.status == 200
            value = response.json()
            change(value)
            route.fulfill(response=response, json=value)

        page.route("**/exports/preview", alter, times=1)
        press(page, "examine")
        expect(page.get_by_role("alert")).to_contain_text("differs from your sharing options")
        expect(at(page, "save")).to_have_count(0)
        expect(at(page, "receiptList")).to_have_count(0)
    print(len(changes), "altered sharing previews refused")


def transfer(browser, root):
    with service(root / "source", extra=("--simulate-providers",)) as (host, code, _):
        c = Client(host, code)
        c.post(zen + "/connect", dict(confirm=True))
        dataset = c.dataset("Table with file receipt", policy)
        draft, origin = acquire(c, c, dataset)
        _, headers = c.call("PUT", "/drafts/" + draft["id"] + "/schema", spec)
        version = c.post(
            "/datasets/" + dataset + "/versions", dict(draft=draft["id"]), match=headers["ETag"]
        )
        run = c.fit(version, recipe)
        copied = c.upload(dataset, sample, spec, version["id"])
        assert "origin" not in copied
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        page.get_by_text("Filter local studies", exact=True).press("Enter")
        record = page.get_by_label("Saved Zenodo record ID", exact=True)
        record.fill("2")
        enter(page, "Apply filters")
        expect(at(page, "catalogue")).to_contain_text("No matching datasets")
        record.fill(origin["recordId"])
        page.get_by_label("Search this library").fill(origin["fileKey"])
        enter(page, "Apply filters")
        expect(at(page, "catalogue")).to_contain_text("Table with file receipt")
        assert not sends(seen)
        narrow(page)
        path = "/datasets/" + dataset + "/versions"
        wrong = c.get(path + "?view=summary&recordId=1")
        wrong["items"][0]["recordId"] = "2"
        page.route("**/api/v1" + path + "?*", lambda route: route.fulfill(json=wrong), times=1)
        enter(page, "Table with file receipt")
        versions = at(page, "versions")
        expect(versions).to_contain_text("Versions unavailable")
        expect(versions.locator("article")).to_have_count(0)
        enter(page, "Retry versions")
        expect(versions).to_contain_text("Record 1")
        expect(versions).to_contain_text("example.csv")
        expect(versions.locator("article")).to_have_count(1)
        expect(at(page, "v0")).to_contain_text(version["id"][:8])
        for altered in (dict(recordId="2"), dict(fileKey="other.csv")):
            changed = dict(version, origin=dict(origin, **altered))
            page.route(
                "**/api/v1/versions/" + version["id"],
                lambda route: route.fulfill(json=changed),
                times=1,
            )
            press(page, "v0")
            expect(page.get_by_role("alert")).to_contain_text("does not match this version")
            expect(at(page, "preview")).to_have_count(0)
        print("Wrong record page, changed record number and substituted file name refused")
        review = at(page, "reviewV0")
        review.locator("summary").press("Enter")
        expect(review).to_contain_text(origin["metadataDigest"])
        review.locator("summary").press("Enter")
        narrow(page)
        enter(page, "Show all versions")
        expect(versions.locator("article")).to_have_count(2)
        expect(at(page, "v0")).to_contain_text(copied["id"][:8])
        enter(page, "Inspect " + run["id"][:8])
        receipt_on_screen(page, origin["metadataDigest"])
        enter(page, "Export")
        opt = at(page, "includeReceipts")
        expect(opt).not_to_be_visible()
        mode = at(page, "mode")
        mode.select_option("recipe")
        expect(opt).to_be_visible()
        expect(opt).not_to_be_checked()
        enter(page, "Review files")
        expect(at(page, "save")).to_be_visible()
        assert "example.csv" not in at(page, "package").text_content()
        opt.press("Space")
        expect(at(page, "save")).to_have_count(0)
        enter(page, "Review files")
        expect(at(page, "receiptList")).to_contain_text("example.csv")
        expect(at(page, "receiptList")).to_contain_text(origin["metadataDigest"])
        mode.select_option("full")
        expect(at(page, "save")).to_have_count(0)
        expect(opt).not_to_be_checked()
        mode.select_option("receipt")
        expect(opt).not_to_be_visible()
        mode.select_option("recipe")
        changed_review(page, origin)
        expect(opt).to_be_checked()
        press(page, "examine")
        expect(at(page, "receiptList")).to_contain_text(origin["versionDoi"])
        digest = at(page, "manifestDigest").inner_text()
        narrow(page)
        with page.expect_download() as pending:
            press(page, "save")
        bundle = root / "recipe.lcr"
        pending.value.save_as(str(bundle))
        data = bundle.read_bytes()
        head, body = data.split(b"\n", 1)
        kind, n = head.split()
        assert kind == b"manifest.json"
        raw = body[: int(n)]
        assert digest == sha(raw)
        m = json.loads(raw)
        assert m["mode"] == "recipe"
        assert m["fileReceipts"] == [dict(source=1, bytes=len(sample), sha256=sha(sample), origin=origin)]
        assert sample not in data and b"searchId" not in data and b"contact" not in data
        assert not errors and not sends(seen)
        page.context.close()
        return data, digest, m, body[int(n) :], run["result"]["hashes"]


def repacked(manifest, rest, old, change):
    m = deepcopy(manifest)
    change(m["fileReceipts"])
    raw = encode(m)
    new = sha(raw)
    assert len(new) == len(old) and rest.count(old.encode()) == 1
    data = b"manifest.json %d\n" % len(raw) + raw + rest.replace(old.encode(), new.encode())
    return data, new


def receive(browser, root, blob, digest, manifest, rest, hashes):
    with service(root / "second") as (host, code, _):
        c = Client(host, code)
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        enter(page, "Replay")

        def inspect(data, expected):
            choose(at(page, "bundle"), "synthetic.lcr", data)
            at(page, "trusted").fill(expected)
            press(page, "inspect")
            expect(at(page, "receiptList")).to_contain_text("example.csv")
            expect(at(page, "receiptList")).to_contain_text("sender")
            expect(at(page, "receiptList")).to_contain_text(sha(sample))
            narrow(page)
            choose(at(page, "match0"), "another-name.csv", sample)
            at(page, "permit").check()
            press(page, "recompute")

        changes = (
            lambda rows: rows.clear(),
            lambda rows: rows.append(rows[0]),
            lambda rows: rows[0].update(source=0),
            lambda rows: rows[0].update(bytes=0),
            lambda rows: rows[0].update(bytes=128 * 2**20 + 1),
            lambda rows: rows[0].update(extra="undeclared"),
            lambda rows: rows[0]["origin"].update(recordId="0"),
            lambda rows: rows[0]["origin"].update(versionDoi=""),
            lambda rows: rows[0]["origin"].update(metadataDigest=None),
            lambda rows: rows[0]["origin"].update(fileKey="../example.csv"),
            lambda rows: rows[0]["origin"].update(fileKey="example.sql"),
            lambda rows: rows[0]["origin"].update(checksum="sha256:" + "0" * 64),
        )
        for change in changes:
            data, new = repacked(manifest, rest, digest, change)
            choose(at(page, "bundle"), "altered.lcr", data)
            at(page, "trusted").fill(new)
            press(page, "inspect")
            expect(page.get_by_role("alert")).to_contain_text("Invalid file receipt list")
            expect(at(page, "receiptList")).to_have_count(0)
            expect(at(page, "recompute")).to_have_count(0)
        assert all(verb == "GET" for verb, _ in seen)
        print(len(changes), "repacked file receipts refused before any POST")
        inspect(*repacked(manifest, rest, digest, lambda rows: rows[0].update(bytes=len(sample) + 1)))
        expect(page.get_by_role("alert")).to_contain_text("DIFFERENT")
        assert ("POST", "/api/v1/datasets") not in seen
        assert not c.get("/datasets")["items"]
        inspect(blob, digest)
        expect(page.get_by_text("Fresh replay · exact match")).to_be_visible(timeout=45000)
        expect(at(page, "transferEvidence")).to_have_count(0)
        result = c.get("/runs")["items"]
        assert len(result) == 1
        run = c.get("/runs/" + result[0]["id"])
        assert run["result"]["hashes"] == hashes
        assert "origin" not in c.get("/versions/" + run["version"])
        assert not c.get("/datasets?recordId=1")["items"]
        assert not errors and not sends(seen) and not c.get(profile)["usage"]["transfers"]
        narrow(page)
        page.context.close()
        print(
            "Keyboard review, new consent, file mismatch before import and offline receipt replay passed"
        )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-origin-") as tmp, sync_playwright() as pw:
        chromium = pw.chromium.launch(
            channel="chrome", headless=True, args=["--disable-background-networking"]
        )
        try:
            root = Path(tmp)
            receive(chromium, root, *transfer(chromium, root))
        finally:
            chromium.close()
