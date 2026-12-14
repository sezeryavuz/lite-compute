"""A historical exact replay may have reproduced a spurious two-group contrast."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
import time
from pathlib import Path

from client import Client, service
from domain import close, method_id
from held_runs import blocked_transfer, old_receipt, pending, pending_attempt
from interface import Checked
from numeric_levels import average, direction, labels, summary, zeroes
from numeric_levels_browser import visit
from playwright.sync_api import sync_playwright
from stages import versions
from upgrade import again, recheck_reader

contrast = dict(method=method_id("welch"), floatReview=True, **direction)
current = "N" * 26


def make(c):
    v = zeroes(c)
    r = c.fit(v, contrast)
    assert "numericLevels" not in r["environment"]
    close(r["result"]["estimates"]["estimate"], -5 / 2)
    old = again(c, r)
    assert old["verification"]["state"] == "exact match"
    text = zeroes(c, labels, text=True)
    intentional = c.fit(text, contrast)
    return v, r, old, c.export(r), old_receipt(c, r), intentional


def review(host, code, v, first, old, bundle, link, intentional):
    c = Checked(host, code)
    grant = c.post(
        "/clients",
        dict(
            grants=["run:read", "export:result"], datasets=[v["dataset"]], expires=int(time.time()) + 300
        ),
    )
    limited = Client(host, bearer=grant["token"])
    for owner in (limited, c):
        j = owner.get("/jobs/" + pending)
        assert j["state"] == "failed" and not j.get("run") and j["error"]["code"] == "LEVEL_REVIEW"
    assert not limited.get("/jobs/" + pending)["recipe"]
    query = "/runs?dataset=" + v["dataset"]
    history = c.get(query)["items"]
    assert len(history) == 2 and all(x["reviewLevels"] for x in history)
    for r in first, old:
        path = "/runs/" + r["id"]
        assert c.get(path) == dict(r, reviewLevels=True)
        Client(host).get(path, expected=401)
        err = limited.get(path, expected=422)["error"]
        assert err["code"] == "LEVEL_REVIEW" and "column" not in err and "-0.0" not in str(err)
        for suffix in ["/replays/preview", "/replays"]:
            assert c.post(path + suffix, match='"prior"', expected=422)["error"]["code"] == "LEVEL_REVIEW"
        for mode in ["receipt", "recipe", "full"]:
            for suffix in ["/exports/preview", "/exports"]:
                err = c.post(
                    path + suffix, dict(mode=mode, audience="lab"), match='"prior"', expected=422
                )
                assert err["error"]["code"] == "LEVEL_REVIEW"
    blocked_transfer(c, v, bundle, link, "LEVEL_REVIEW")
    assert c.get(query)["items"] == history
    # Same spelling and contrast on a text column retain their original meaning.
    assert c.get("/runs/" + intentional["id"]) == intentional
    c.export(intentional, mode="receipt")
    corrected = c.fit(v, summary)
    average(corrected)
    job = limited.get("/jobs/" + corrected["job"])
    assert not job["recipe"] and "numericLevels" not in job
    compare = "/runs/" + corrected["id"] + "/compare?with="
    diff = c.get(compare + old["id"])
    assert diff["reviewLevels"] and "method" in diff["differences"]
    assert "reviewLevels" not in c.get(compare + corrected["id"])
    if versions()["parser"] != v["table"]["quality"]["implementation"]:
        return recheck_reader(c, v, corrected)
    return corrected


if __name__ == "__main__":
    before, after = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    assert before != after
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-level-history-") as tmp:
        root = Path(tmp) / "lab"
        with service(root, executable=before) as (host, code, _):
            inputs = make(Client(host, code))
        pending_attempt(root, inputs[0], summary)
        with service(root, False, executable=after) as (host, code, _), sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", args=["--disable-background-networking"])
            try:
                visit(browser, host, code, 320, archived=True)
            finally:
                browser.close()
        with service(root, False, executable=after) as (host, code, _):
            updated = review(host, code, *inputs)
        pending_attempt(root, inputs[0], summary, marker="equal-zero@1", job_id=current)
        with service(root, False, executable=after) as (host, code, _):
            c = Client(host, code)
            resumed = c.wait({"id": current})
            average(resumed)
            assert c.get("/runs/" + inputs[1]["id"]) == dict(inputs[1], reviewLevels=True)
            assert c.get("/runs/" + updated["id"]) == updated
            same = again(c, updated)
            assert same["verification"]["state"] == "exact match" and not same["verification"]["cache"]
            assert same["result"]["hashes"] == updated["result"]["hashes"]
    print(
        "Historical numeric split held for review. Restricted receipts, saved transfers and uncertain jobs blocked."
    )
    print("Text contrast unchanged. Corrected groups, recovery and exact replay survived restart.")
