"""Review a single file receipt and carry the evidence across offline installations."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path

from client import Client, service, sha
from playwright.sync_api import expect, sync_playwright
from provider_access import profile, zen
from provider_metadata import acquire, spec
from provider_sharing import policy, recipe, sample
from provider_transfer_browser import at, press, receipt_on_screen, sends
from replay import encode
from replay_browser import choose, enter, local, narrow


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
        errors, seen = [], []
        page = local(browser, c, errors, seen)
        enter(page, "Table with file receipt")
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
        opt.check()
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


def changed_size(m, rest, old):
    m["fileReceipts"][0]["bytes"] += 1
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

        inspect(*changed_size(manifest, rest, digest))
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
