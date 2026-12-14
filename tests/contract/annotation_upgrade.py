"""Verify field interpretation across a preparation-only change."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
import study_identity as pins
from ancestry import rows
from client import Client, service, sha
from host_client import check, migrated, primary
from interface import Checked
from interpretation import (
    check_copies,
    clock_profile,
    clock_reasons,
    clock_schema,
    clock_source,
    clock_steps,
    distance_reasons,
)
from stages import versions
from unit_labels_browser import fit, open_page
from update_pair import check_layers
from upgrade import admin, again

title = "Instruments"
sort = dict(op="sort", keys=["stamp"])


def layers(name, before, after):
    # Only the transformation source set changes. The original parser
    # and the method implementation must still match their reviewed sets.
    current = dict(parser=pins.reader, transform=pins.new_preparation, analysis=pins.current)
    prior = dict(current, transform=pins.pre_annotation_preparation)
    assert versions() == current
    assert before["environment"]["implementations"] == prior
    assert after["environment"]["implementations"] == current
    for old, r in ((True, before), (False, after)):
        env = r["environment"]
        if (env["os"], env["arch"]) == ("darwin", "arm64"):
            assert r["result"]["hashes"] == pins.mac_layers(name, prior_annotations=old)


def old_result(c, v, run):
    assert c.get("/versions/" + v["id"]) == v
    assert c.get("/runs/" + run["id"]) == run
    assert run["result"]["exclusions"]["reasons"] == dict(
        stamp=clock_reasons, dist=distance_reasons, at={"null": 3}, y={"null": 4}
    )
    assert all("offsets" not in item for item in rows(c, v)["items"])
    assert again(c, run)["verification"]["state"] == "exact match"


def denied(value):
    assert value["error"]["code"] == "ANNOTATION_REVIEW"


def check_screen(root, new):
    with service(root, False, executable=new) as (host, code, _), sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
        try:
            page, errors = open_page(browser, host, code, 320, title)
            at = lambda name: page.locator("#" + name)
            enter = lambda name: at(name).press("Enter")
            expect(at("history")).to_contain_text("review missing reasons and time offsets")
            expect(at("history")).not_to_contain_text("exact match")
            enter("run0")
            warning = page.get_by_text("Review missing reasons and time offsets.", exact=True)
            expect(warning).to_be_visible()
            for name in ("export", "verify", "again"):
                expect(at(name)).to_have_count(0)
            fit(page)
            enter("reopen")
            enter("v0")
            expect(warning).to_be_visible()
            expect(at("preview")).to_have_count(0)
            expect(at("inspectRecords")).to_be_visible()
            fit(page)
            enter("showEarlier")
            enter("v3")
            expect(at("transform")).to_be_visible()
            expect(warning).to_have_count(0)
            assert not errors
        finally:
            browser.close()


def transition(base, old, new):
    root = base / "library"
    snapshot = base / "snapshot"
    controls = base / "controls"
    target = base / "restored"
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        main = primary(c)
        raw = c.upload(c.dataset(title), clock_source, clock_schema)
        safe = c.transform(raw, [sort])
        first = c.transform(raw, clock_steps)
        assert first["transform"]["steps"] == clock_steps
        child = c.transform(first, [sort])
        run = c.fit(first, clock_profile)
        old_result(c, first, run)
        rp = "/runs/" + run["id"]
        bundle = c.export(run)
        body = dict(mode="receipt", audience="lab")
        _, h = c.call("POST", rp + "/exports/preview", body)
        ex = c.post(rp + "/exports", body, match=h["ETag"])
        expath = "/exports/" + ex["id"]
        assert c.get(expath + "/manifest")["mode"] == "receipt"
        standalone = c.upload(c.dataset("Separate operations"), clock_source, clock_schema)
        cast = c.transform(standalone, clock_steps[:1])
        copied = c.transform(standalone, clock_steps[-1:])
        assert "offsets" not in rows(c, cast)["items"][0]
        assert rows(c, copied)["items"][1]["missing"][-1]["reason"] == "null"
        withdrawn = c.dataset("Withdrawn after snapshot")
    print("Reproduced lost offsets and reasons in separate and combined preparations")
    digest = admin(old, base, "backup", "--data", root, "--out", snapshot)
    assert sha((snapshot / "index.json").read_bytes()) == digest
    sizes = [
        int(admin(exe, base, "verify-backup", "--from", snapshot, "--sha256", digest))
        for exe in (old, new)
    ]
    assert sizes[0] == sizes[1] > 0
    assert json.loads(admin(new, base, "migrate", "--data", root, "--out", base / "unused")) == dict(
        schema=2, previous=2, applied=False
    )
    assert not (base / "unused").exists()
    with service(root, False, executable=new) as (host, code, _):
        c = Checked(host, code)
        owner = Client(host)
        owner.headers = c.headers
        for v in (raw, safe, standalone):
            assert c.get("/versions/" + v["id"]) == v
        for v in (cast, copied, first, child):
            path = "/versions/" + v["id"]
            assert c.get(path) == dict(v, reviewAnnotations=True)
            assert len(rows(c, v)["items"]) == 5
            c.transform(v, [sort], error="ANNOTATION_REVIEW")
            denied(c.post(path + "/preview", clock_profile, expected=422))
            denied(c.post(path + "/jobs", clock_profile, match='"stale"', expected=422))
        link = dict(op="join", keys={"stamp": "at"}, how="left", cardinality="1:1", prefix="input_")
        c.transform(safe, [link], right=first["id"], error="ANNOTATION_REVIEW")
        assert c.get(rp) == dict(run, reviewAnnotations=True)
        for suffix in ("", "?view=summary"):
            summaries = c.get("/datasets/" + raw["dataset"] + "/versions" + suffix)["items"]
            assert [r.get("reviewAnnotations", False) for r in summaries] == [True, True, False, False]
        history = c.get("/runs?dataset=" + raw["dataset"])["items"]
        assert len(history) == 2 and all(r["reviewAnnotations"] for r in history)
        # A disallowed audience gets no detail about the preparation.
        denied_audience = owner.post(
            rp + "/exports/preview", dict(body, audience="not-approved"), expected=403
        )
        assert denied_audience["error"]["code"] == "FORBIDDEN"
        for mode in ("receipt", "recipe", "full"):
            denied(c.post(rp + "/exports/preview", dict(body, mode=mode), expected=422))
        for suffix in ("/manifest", "/parts/checksums.sha256", "/bundle"):
            owner.get(expath + suffix, expected=403)
        grant = c.post(
            "/clients",
            dict(grants=["run:read"], datasets=[raw["dataset"]], expires=int(time.time()) + 300),
        )
        denied(Client(host, bearer=grant["token"]).get(rp, expected=422))
        Client(host).get(rp, expected=401)
        denied(c.post(rp + "/replays/preview", expected=422))
        owner.replay(first, bundle, bad="ANNOTATION_REVIEW")
        files, sums = bundle
        inspection = dict(
            manifest=json.loads(files["manifest.json"]),
            plan=json.loads(files["recipe.json"]),
            reference=json.loads(files["result.json"]),
            environment=json.loads(files["environment.json"]),
            checksums=sums,
        )
        denied(c.post("/replays/inspect", inspection, expected=422))
        print(
            "Saved rows readable. Four preparation holds, earlier ticket, replay, exports and client checked"
        )
    check_screen(root, new)
    print("320 px keyboard review and original version navigation passed")
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        rebuilt = c.transform(raw, clock_steps)
        assert first["table"]["typed"] == rebuilt["table"]["typed"]
        corrected = check_copies(c, rebuilt)
        diff = c.get(rp + "/compare?with=" + corrected["id"])
        assert diff["reviewAnnotations"] and diff["lineage"][0][-1]["reviewAnnotations"]
        assert not diff["lineage"][1][-1].get("reviewAnnotations")
        assert again(c, corrected)["verification"]["state"] == "exact match"
        assert c.get(rp) == dict(run, reviewAnnotations=True)
        report = migrated(c, main, inspect_layers=layers)
        check_layers(report, preparation_only=True)
        print("Retained result hashes", [report[k]["retained"] for k in "ABC"], "of 27")
        c.post("/datasets/" + withdrawn + "/revoke")
    policy = admin(new, base, "controls", "--data", root, "--out", controls)
    admin(
        old,
        base,
        "restore",
        "--data",
        target,
        "--from",
        snapshot,
        "--sha256",
        digest,
        "--controls",
        controls,
        "--controls-sha256",
        policy,
    )
    with service(target, False, executable=old) as (host, code, _):
        c = Client(host, code)
        c.get("/datasets/" + withdrawn + "/versions", expected=404)
        old_result(c, first, run)
        assert c.export(run) == bundle
        check(c, main, True)
    print(
        "Earlier snapshot restored, withdrawal preserved and all four studies matched",
        sizes[0],
        "verified bytes",
    )


if __name__ == "__main__":
    old, new = (Path(x).resolve(strict=True) for x in sys.argv[1:])
    assert not old.samefile(new)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-annotations-") as tmp:
        transition(Path(tmp), old, new)
