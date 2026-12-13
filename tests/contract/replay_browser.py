"""Exchange a restricted, joined study without republishing the input rows."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from client import Client, rights, service, sha
from comparisons import welch
from formats import col
from playwright.sync_api import expect, sync_playwright
from transform import assay, assay_schema, clean

keys = b"sample,code\n001,a\n002,b\n"


def local(browser, c, errors, seen):
    page = browser.new_page(viewport=dict(width=320, height=740), color_scheme="dark")
    page.set_default_timeout(16000)
    site = "http://" + c.host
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

    def guard(route):
        url = urlsplit(route.request.url)
        if url.netloc != c.host:
            errors.append("external request")
            return route.abort()
        seen.append((route.request.method, url.path))
        return route.continue_()

    page.route("**/*", guard)
    page.on("pageerror", lambda e: errors.append(e.name))
    page.goto(site + "/")
    return page


def enter(page, name):
    target = page.get_by_role("button", name=name, exact=True)
    expect(target).to_be_enabled()
    target.focus()
    page.keyboard.press("Enter")


def narrow(page):
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert page.evaluate("!sessionStorage.length&&!localStorage.length&&!document.cookie")


def send(browser, temp, errors):
    policy = dict(rights, rows=False, originals=False, citation='Assay <img src="/unexpected">')
    with service(temp / "sender") as (host, code, _):
        c = Client(host, code)
        d = c.dataset("Protected assay", policy)
        v = c.transform(c.upload(d, assay, assay_schema()), clean)
        lookup = dict(format="csv", columns=[col("sample", "id"), col("code", "text")])
        other = c.upload(c.dataset("Key mapping", policy), keys, lookup)
        join = [dict(op="join", keys={"sample": "sample"}, cardinality="1:1", how="left", prefix="ref_")]
        table = c.transform(v, join, right=other["id"])
        run = c.fit(table, welch)
        seen = []
        page = local(browser, c, errors, seen)
        enter(page, "Protected assay")
        enter(page, "Inspect " + run["id"][:8])
        enter(page, "Export")
        select = page.locator("#mode")
        expect(select.locator("option")).to_have_count(2)
        assert select.locator('option[value="full"]').count() == 0
        manifest = {}
        for mode in ("recipe", "receipt"):
            named, sums = c.export(run, mode)
            assert all(not label.startswith("source-") for label in named)
            manifest[mode] = sha(named["manifest.json"])
            select.select_option(mode)
            expect(page.locator("#save")).to_have_count(0)
            enter(page, "Review files")
            expect(page.locator("#package code")).to_have_text(manifest[mode])
            narrow(page)
            with page.expect_download() as download:
                enter(page, "Confirm and save")
            p = temp / (mode + ".lcr")
            assert download.value.suggested_filename == p.name
            url = urlsplit(download.value.url)
            assert (
                url.netloc == host
                and url.path.startswith("/api/v1/exports/")
                and url.path.endswith("/bundle")
                and not url.query
            )
            download.value.save_as(str(p))
            content = {**named, "checksums.sha256": sums.encode()}
            expected = b"".join(f"{k} {len(v)}\n".encode() + v for k, v in content.items())
            assert p.read_bytes() == expected
        assert not any("/parts/" in path for _, path in seen)
        page.context.close()
        return manifest, run["result"]["hashes"]


def choose(target, name, contents):
    target.set_input_files(dict(name=name, mimeType="application/octet-stream", buffer=contents))


def reader_limits(page):
    # Blob references keep the payload outside the JS heap. The source
    # just exceeds the small profile, while fitting the laptop profile.
    limits = page.evaluate(
        r"""async()=>{
        const one = new Blob([new Uint8Array(2**20)]);
        const size = 128*2**20+1;
        const payload = new Blob([...Array(128).fill(one),"x"]);
        const file = new Blob(["manifest.json 2\n{}source-01.csv "+size+"\n",payload,"checksums.sha256 1\n."]);
        let reads=[];
        const original=Blob.prototype.arrayBuffer;
        Blob.prototype.arrayBuffer=function(){
            reads.push(this.size);
            if (this.size>101) throw new Error("unbounded frame read");
            return original.call(this);
        };
        try{
            const result=[];
            for (const [source,saved] of [[size-1,size],[size,size-1],[size,size]]){
                try{
                    const {files}=await bundleFrames(file,{source,saved},()=>{});
                    result.push(files.get("source-01.csv").size===size);
                }catch(e){
                    if(!e.message.startsWith("BLOCKED")) throw e;
                    result.push(false);
                }
            }
            return [result,Math.max(...reads)];
        }finally{Blob.prototype.arrayBuffer=original}
        }"""
    )
    assert limits == [[False, False, True], 101]
    assert page.evaluate(
        r"""()=>{
            const valid='{"label":"𝄞"}';
            if (readControl(encoder.encode(valid)).label!=="𝄞")return false;
            for(const s of ['{"x":"\\ud800"}','{"\\ud800":0}','{"x":1,"x":1}','{"x":9007199254740993}','{"x":1.0}']){
                try { readControl(encoder.encode(s));return false }
                catch(e) {if(!e.message.startsWith("CORRUPT")) return false}
            }
            return true;
        }"""
    )


def receive(browser, temp, errors, manifest, expected):
    with service(temp / "recipient") as (host, code, _):
        c = Client(host, code)
        seen = []
        page = local(browser, c, errors, seen)
        enter(page, "Replay")
        reader_limits(page)
        picker = page.locator("#bundle")
        trusted = page.locator("#trusted")
        warning = page.get_by_role("alert")
        transfer = page.locator("#transfer")
        receipt = (temp / "receipt.lcr").read_bytes()
        recipe = (temp / "recipe.lcr").read_bytes()

        def inspect(blob):
            choose(picker, "private-label.lcr", blob)
            enter(page, "Inspect bundle")

        for malformed in [
            b"\xef\xbb\xbf" + receipt,
            receipt[:-1],
            receipt + b"x",
            receipt + receipt,
            receipt.replace(b"manifest.json ", b"manifest.json 0", 1),
            receipt.replace(b"manifest.json ", b"manifest.json\r ", 1),
            receipt.replace(b"manifest.json", b"../result.txt", 1),
            receipt.replace(b"result.json", b"source-01.csv", 1),
            receipt.replace(b'"reproducible":false', b'"reproducible":true ', 1),
            receipt[:-1] + b"\r",
            b"manifest.json 1048577\n" + b"0" * 1048577,
        ]:
            inspect(malformed)
            expect(warning).to_be_visible()
            expect(transfer).to_be_empty()
        trusted.fill(manifest["recipe"])
        inspect(receipt)
        expect(warning).to_contain_text("manifest differs")
        trusted.fill(manifest["receipt"].upper())
        inspect(receipt)
        expect(transfer).to_contain_text("cannot reproduce")
        expect(transfer).to_contain_text("mg/L")
        expect(transfer).not_to_contain_text("B minus A")  # group labels are withheld
        expect(page.locator("#permit")).to_have_count(0)
        assert all(method == "GET" for method, _ in seen)
        narrow(page)
        trusted.fill(manifest["recipe"])
        expect(transfer).to_be_empty()
        inspect(recipe)
        expect(transfer).to_contain_text("independently")
        expect(transfer.locator("img")).to_have_count(0)
        expect(transfer.locator('input[type="file"]')).to_have_count(2)
        assert all(path != "/unexpected" for _, path in seen)
        permit = page.locator("#permit")
        choose(page.locator("#match0"), "one.csv", assay)
        permit.check()
        enter(page, "Import and replay")
        expect(warning).to_contain_text("INCOMPLETE")
        choose(page.locator("#match2"), "two.csv", keys.replace(b"001", b"003"))
        expect(permit).not_to_be_checked()
        enter(page, "Import and replay")
        expect(warning).to_contain_text("Confirm rights")
        permit.check()
        enter(page, "Import and replay")
        expect(warning).to_contain_text("DIFFERENT")
        assert not c.get("/datasets")["items"]
        assert ("POST", "/api/v1/datasets") not in seen
        narrow(page)
        choose(page.locator("#match2"), "two.csv", keys)
        permit.check()
        enter(page, "Import and replay")
        expect(page.get_by_text("Fresh replay · exact match")).to_be_visible(timeout=45000)
        assert len(c.get("/datasets")["items"]) == 2
        replay = c.get("/runs")["items"]
        assert len(replay) == 1
        run = c.get("/runs/" + replay[0]["id"])
        assert run["result"]["hashes"] == expected
        assert run["verification"]["cache"] is False
        c.post("/runs/" + run["id"] + "/exports/preview", dict(mode="full", audience="lab"), expected=403)
        narrow(page)
        page.context.close()


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-exchange-") as root,
        sync_playwright() as pw,
    ):
        browser = pw.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--disable-background-networking", "--disable-component-update"],
        )
        try:
            errors = []
            temp = Path(root)
            manifest, expected = send(browser, temp, errors)
            receive(browser, temp, errors, manifest, expected)
            assert not errors, errors
        finally:
            browser.close()
    print(
        "Streamed receipt, independent manifest, corrupt frames, two restricted sources and joined replay passed"
    )
