"""Inspect entire pairs of immutable distribution evaluations without recomputing them."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import time
from pathlib import Path

import evaluation_examples as ex
from client import Client, service, sha
from domain import close
from interface import Checked, compile_rule, doc


def endpoint(a, b):
    return "/runs/" + a["id"] + "/diagnostics/changes?with=" + b["id"]


def read(c, a, b, suffix=""):
    page = c.get(endpoint(a, b) + suffix)
    assert page["method"] == ex.version and page["alignment"] == "ordinal"
    assert page["runs"] == [a["id"], b["id"]]
    assert page["versions"] == [a["version"], b["version"]]
    assert page["sha256"] == [r["result"]["hashes"]["diagnostics"] for r in (a, b)]
    assert page["evaluated"] == [r["result"]["counts"]["used"] for r in (a, b)]
    for name in ("distribution", "operation"):
        assert page[name] == a["recipe"][name] == b["recipe"][name]
    assert page["unit"] == a["result"]["estimates"]["unit"] == b["result"]["estimates"]["unit"]
    assert page["shared"] + page["referenceOnly"] == page["evaluated"][0]
    assert page["shared"] + page["currentOnly"] == page["evaluated"][1]
    assert page["unresolved"] == 0
    assert len(page["items"]) == min(page["limit"], max(0, page["total"] - page["offset"]))
    return page


def single(c, a, b, record, change):
    result = read(c, a, b)
    assert result["offset"] == 0 and result["limit"] == 50
    assert result["inputChanges"] == result["total"] == 1
    assert result["outputChanges"] == int(change == "both")
    (row,) = result["items"]
    assert row["change"] == change and row["record"] == record
    assert row["before"] == ex.page(c, a, record - 1)
    assert row["after"] == ex.page(c, b, record - 1)
    return row


def positions(c, a, b):
    for x, y, order in [
        (a, b, ["reference_only", "both", "current_only"]),
        (b, a, ["current_only", "both", "reference_only"]),
    ]:
        diff = read(c, x, y)
        assert (diff["total"], diff["shared"], diff["referenceOnly"], diff["currentOnly"]) == (3, 3, 1, 1)
        assert diff["inputChanges"] == diff["outputChanges"] == 1
        assert [k["record"] for k in diff["items"]] == [2, 3, 4]
        assert [k["change"] for k in diff["items"]] == order
        first, middle, last = diff["items"]
        assert first["after" if x == a else "before"] is None
        assert last["before" if x == a else "after"] is None
        close([middle[k]["value"] for k in ("before", "after")], [0.5, 0.25] if x == a else [0.25, 0.5])
        assert middle == read(c, x, y, "&offset=1&limit=1")["items"][0]
    same = read(c, a, a)
    assert same["total"] == 0 and same["items"] == [] and same["shared"] == 4
    print("Filter gaps, one-sided positions, reversal and unchanged re-read checked")


def controls(c, a, b):
    path = endpoint(a, b)
    base = path.split("?")[0]
    for suffix in (
        "",
        "?with=",
        "?with=%xx",
        "?with=x&limit=0",
        "?with=x&limit=201",
        "?with=x&offset=-1",
        "?with=x&offset=9007199254740992",
        "?with=x&with=y",
        "?with=x&limit=1&limit=2",
        "?with=x&offset=1&offset=2",
        "?with=x&match=study",
        "?with=x&operation=cdf",
    ):
        assert c.get(base + suffix, expected=422)["error"]["code"] == "INVALID_REQUEST"
    c.get(base + "?with=" + "A" * 26, expected=404)
    c.get("/runs/" + "A" * 26 + "/diagnostics/changes?with=" + a["id"], expected=404)
    Client(c.host).get(path, expected=401)

    def grant(dataset, scopes, expiry=None):
        key = c.post(
            "/clients", dict(grants=scopes, datasets=[dataset], expires=expiry or int(time.time()) + 120)
        )
        return Checked(c.host, bearer=key["token"])

    ds = a["dataset"]
    full = ["data:read", "run:read"]
    grant(ds, ["run:read"]).get(path, expected=403)
    grant(ds, ["data:read"]).get(path, expected=403)
    grant(c.dataset("Another set"), full).get(path, expected=404)
    reader = grant(ds, full)
    assert reader.get(path) == c.get(path)
    expires = int(time.time()) + 3
    short = grant(ds, full, expires)
    assert short.get(path) == reader.get(path)
    time.sleep(max(0, expires + 0.1 - time.time()))
    short.get(path, expected=401)
    c.post("/datasets/" + ds + "/revoke")
    reader.get(path, expected=404)
    c.get(path, expected=404)
    print(
        "Twelve bad queries, anonymous, insufficient, unrelated, scoped, expired and withdrawn access checked"
    )


def pages(c, a, b):
    allrows = []
    for offset in (0, 200, 400, 600):
        rows = read(c, a, b, f"&limit=200&offset={offset}")
        assert rows["total"] == rows["inputChanges"] == rows["shared"] == 401
        assert rows["outputChanges"] == 400
        assert rows["offset"] == offset and rows["limit"] == 200
        allrows.extend(rows["items"])
    assert [item["record"] for item in allrows] == list(range(1, 402))
    assert all(
        item["change"] == "both" and item["before"]["value"] == 0 and item["after"]["value"] == 1
        for item in allrows[:-1]
    )
    final = allrows[-1]
    assert final["change"] == "input" and final["before"]["value"] == final["after"]["value"] == 1
    print("401 inputs, 400 discrete cutoff changes, one equal cutoff and empty final page checked")


def malformed(c, a, b):
    report = read(c, a, b)
    (row,) = report["items"]
    after = row["after"]

    def replace(**patch):
        return dict(report, items=[dict(row, after=dict(after, **patch))])

    rule = compile_rule(json.dumps(doc["components"]["schemas"]["EvaluationChanges"]))
    for changed in [
        dict(report, runs=[a["id"]]),
        dict(report, sha256=report["runs"]),
        dict(report, alignment="unique"),
        dict(report, total=20001),
        dict(report, outputChanges=-1),
        dict(report, limit=0),
        dict(report, items=[dict(row, before=None)]),
        dict(report, items=[dict(row, change="reference_only")]),
        replace(logValue=0),
        replace(reason="unknown"),
        replace(value=1),
        replace(boundary=False),
        replace(value=None),
        replace(record=0),
        replace(extra=False),
    ]:
        assert not rule.is_valid(changed)
    print("Fifteen altered responses rejected by the distribution change schema")


def check(c, root):
    _, (a, b) = ex.last(c)
    assert single(c, a, b, 10000, "both")["after"]["boundary"]
    compare = "/runs/" + a["id"] + "/compare?with=" + b["id"]
    assert "diagnosticDigests" not in c.get(compare)
    assert c.get(compare + "&match=study")["diagnosticDigests"] == [r["detail"]["sha256"] for r in (a, b)]
    malformed(c, a, b)
    _, (x, y) = ex.counts(c)
    pages(c, x, y)
    _, (low, high) = ex.tails(c)
    log = single(c, low, high, 1, "both")
    for side, expected in zip(["before", "after"], [-800, -801], strict=True):
        assert log[side]["value"] is None and abs(log[side]["logValue"] - expected) <= 1e-6
    for i, (u, v) in enumerate(ex.densities(c)):
        single(c, u, v, 1, "input" if i == 1 else "both")
    versions, (one, two) = ex.gaps(c)
    positions(c, one, two)
    for request in [
        ex.calculation("f", "cdf", df1=2, df2=2),
        ex.calculation("f", "survival", df1=2, df2=4),
        ex.calculation("t", "survival", df=2),
        dict(method="moments@1.0.0", response="x", floatReview=True),
    ]:
        other = c.fit(versions[0], request)
        assert c.get(endpoint(one, other), expected=422)["error"]["code"] == "UNAVAILABLE"
    c.get(endpoint(one, a), expected=422)
    print("Both positive tails, unit density, Poisson mass, CDF and five incompatible pairs checked")
    controls(c, one, two)
    # Change the final row without changing the length. A request that would
    # return only the first change still has to fail, in its own fresh library.
    path = root / "objects" / y["detail"]["id"]
    content = path.read_bytes()
    assert sha(content) == y["detail"]["sha256"]
    lines = content.splitlines(keepends=True)
    assert len(lines) == 401 and b"0.75" in lines[-1]
    lines[-1] = lines[-1].replace(b"0.75", b"0.74", 1)
    path.write_bytes(b"".join(lines))
    failure = c.get(endpoint(x, y) + "&limit=1", expected=503)
    assert failure["error"]["code"] == "STORAGE" and "items" not in failure
    print("A damaged last record suppressed the whole first page")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-evaluations-") as tmp:
        library = Path(tmp) / "library"
        with service(library) as (host, code, _):
            check(Checked(host, code), library)
