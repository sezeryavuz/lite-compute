"""Review earlier blank sampling keys without rewriting or silently reusing them."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
import time
from pathlib import Path

from ancestry import rows
from client import Client, service
from domain import source
from formats import col
from interface import Checked
from key_names import check_counts, named, profile, request
from matching import link
from playwright.sync_api import expect, sync_playwright
from unit_labels_browser import fit, open_page
from upgrade import again


def make(c):
    v = named(c)
    old = c.fit(v, dict(profile, method="profile@1.0.0"))
    e = old["result"]["estimates"]
    assert (e["distinctUnits"], e["duplicates"], e["unknownUnitKeys"]) == (3, 3, 0)
    original = c.fit(v, request)
    assert original["result"]["estimates"]["estimate"] == 2
    repeated = again(c, original)
    assert repeated["verification"]["state"] == "exact match"
    fields = [col("subject", "id"), col("note", "text")]
    left = source(c, [("", "L")], fields)
    right = source(c, [("", "R")], fields)
    prior = c.transform(left, [link], right=right["id"])
    assert rows(c, prior)["items"][0]["right"] == [1]
    return v, old, original, repeated, prior, c.export(original)


def display(browser, host, code):
    page, errors = open_page(browser, host, code, 320, "Visit identity")
    posted = []

    def track(req):
        if req.method == "POST" and req.url.endswith(("/jobs", "/replays")):
            posted.append(req.method)

    page.on("request", track)
    el = lambda name: page.locator("#" + name)
    expect(el("history").get_by_text("Review sampling keys")).to_have_count(3)
    expect(el("history")).not_to_contain_text("exact match")
    el("run0").press("Enter")
    main = page.locator("main")
    expect(main).to_contain_text("a blank ID as a participant")
    expect(main).not_to_contain_text("Recorded replay · exact match")
    fit(page)
    el("reopen").press("Enter")
    el("run2").press("Enter")
    expect(main).to_contain_text("Blank identifiers could count as distinct participants")
    expect(main).to_contain_text("3 distinct units")
    expect(main).not_to_contain_text("Missing and blank keys count as unidentified")
    expect(el("verify")).to_have_count(0)
    expect(el("again")).to_have_text("Review profile@1.0.1")
    fit(page)
    el("again").press("Enter")
    expect(el("method")).to_have_value("profile@1.0.1")
    assert not errors and not posted


def check(host, code, v, old, original, repeated, prior, bundle):
    c = Checked(host, code)
    grant = c.post(
        "/clients",
        dict(
            grants=["run:read", "export:result"], datasets=[v["dataset"]], expires=int(time.time()) + 300
        ),
    )
    scoped = Client(host, bearer=grant["token"])
    checked = c.get("/runs?dataset=" + v["dataset"])["items"]
    assert len(checked) == 3 and all(item["reviewSampling"] for item in checked)
    for run in (old, original, repeated):
        url = "/runs/" + run["id"]
        assert c.get(url) == dict(run, reviewSampling=True)
        receipt = scoped.get(url)
        assert "REVIEW_SAMPLING_KEYS" in receipt["warnings"]
        assert "REVIEW_SAMPLING_KEYS" not in (run["result"]["warnings"] or [])
        assert "recipe" not in receipt and "environment" not in receipt
        exported, _ = scoped.export(run, "receipt")
        assert json.loads(exported["result.json"]) == receipt
        Client(host).get(url, expected=401)
    assert c.get("/versions/" + prior["id"]) == dict(prior, reviewKeys=True)
    c.transform(prior, [dict(op="sort", keys=["subject"])], error="KEY_REVIEW")
    assert c.export(original) == bundle
    denied = c.post("/runs/" + old["id"] + "/replays/preview", expected=422)
    assert denied["error"]["code"] == "BLOCKED"
    path = "/runs/" + original["id"] + "/replays"
    review, h = c.call("POST", path + "/preview")
    assert review["cache"] is False
    c.wait(c.post(path, match=h["ETag"]), "UNIT_KEY")
    assert len(c.get("/runs?dataset=" + v["dataset"])["items"]) == 3
    check_counts(c, v)
    selected = c.fit(v, dict(request, where=[dict(column="subject", op="ne", value="")]))
    assert selected["result"]["estimates"]["estimate"] == 2.5
    assert "reviewSampling" not in selected
    diff = c.get("/runs/" + original["id"] + "/compare?with=" + selected["id"])
    assert diff["reviewSampling"] and diff["before"]["estimate"] == 2 and diff["after"]["estimate"] == 2.5
    fresh = again(c, selected)
    assert fresh["verification"]["state"] == "exact match"
    assert c.get("/runs/" + original["id"]) == dict(original, reviewSampling=True)
    return selected


if __name__ == "__main__":
    older, newer = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    assert older != newer
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-sampling-") as tmp:
        root = Path(tmp) / "lab"
        with service(root, executable=older) as (host, code, _):
            inputs = make(Client(host, code))
        with service(root, False, executable=newer) as (host, code, _), sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
            try:
                display(browser, host, code)
            finally:
                browser.close()
        with service(root, False, executable=newer) as (host, code, _):
            selected = check(host, code, *inputs)
        with service(root, False, executable=newer) as (host, code, _):
            c = Client(host, code)
            assert c.get("/runs/" + selected["id"]) == selected
            assert c.get("/runs/" + inputs[2]["id"]) == dict(inputs[2], reviewSampling=True)
    print(
        "Prior profile and paired result retained, review visible in history, keyboard view and restricted receipts"
    )
    print(
        "Earlier blank join held, no-cache replay refused, identified pairs only give 2.5 through restart"
    )
