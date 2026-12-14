"""Require a complete, exact visit key on both sides of a paired comparison."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import time
from pathlib import Path

import visit_examples as ex
from client import Client, service
from formats import col
from interface import Checked, compile_rule, doc
from summary_examples import pair

study = "&match=study"


def compare(c, a, b):
    return c.get(ex.endpoint(a, b, study))


def matched(c, a, b, expected):
    diff = compare(c, a, b)
    report = diff["rowChanges"]
    assert (report["key"], report["visit"], report["alignment"]) == ("id", "arm", "unit_visit")
    assert ex.records(report) == expected and "Matched each unit and visit" in diff["basis"]
    return report


def fallback(c, a, b, reason):
    diff = compare(c, a, b)
    report = diff["rowChanges"]
    assert report["key"] is None and "visit" not in report
    assert report["alignment"] == reason, report["alignment"]
    assert "unit and visit" in diff["basis"] and "positions only" in diff["basis"]
    assert all(e["record"] == e["otherRecord"] for e in report["edits"] if not e.get("operation"))
    return report


def verify_contract(c, a, b):
    legacy = c.get(ex.endpoint(a, b))["rowChanges"]
    assert legacy["key"] is None and legacy["alignment"] == "non_unique" and "visit" not in legacy
    assert ex.records(legacy) == ex.positional
    report = matched(c, a, b, ex.matched)
    matched(c, b, a, ex.reversed_match)
    for value in (
        "&match=",
        "&match=unit",
        "&match=id,arm",
        "&match=study&match=study",
        "&with=" + b["id"],
        "&match=study&visit=y",
        "&column=arm",
        "&match=%xx",
    ):
        c.get(ex.endpoint(a, b, value), expected=422)
    rule = compile_rule(json.dumps(doc["components"]["schemas"]["ChangeReport"]))
    for bad in (
        {k: v for k, v in report.items() if k != "visit"},
        dict(report, visit=None),
        dict(report, key=None),
        dict(report, alignment="unique"),
        dict(report, alignment="ordinal"),
        dict(legacy, visit="arm"),
        dict(legacy, key="id"),
        dict(legacy, alignment="unit_visit"),
        dict(legacy, alignment="unique"),
    ):
        assert not rule.is_valid(bad)
    print(
        "Complete comparisons in both directions, unchanged default, eight bad queries and nine invalid responses"
    )


def other_designs(c, versions, runs):
    a, b = runs
    ranks = [c.fit(v, ex.ranked) for v in versions]
    matched(c, *ranks, ex.matched)
    matched(c, ranks[0], b, ex.matched)
    reverse = c.fit(versions[1], dict(ex.choices, contrast=list(reversed(ex.labels))))
    matched(c, a, reverse, ex.matched)
    assert "contrast" in compare(c, a, reverse)["differences"]
    # One matching field is insufficient when the other design is descriptive.
    profile = c.fit(
        versions[1],
        dict(method="profile@1.0.1", columns=["y"], design=dict(kind="unknown", unitKey="id")),
    )
    assert ex.records(fallback(c, a, profile, "ordinal")) == ex.positional
    fallback(c, profile, a, "ordinal")
    assert "rowChanges" not in compare(c, a, ranks[0])
    print("Paired t, signed ranks, reversed contrast, different designs and unchanged typed rows checked")


def filtered(c, case, title="Excluded visits"):
    fields = [dict(f, nulls=["NA"]) if i <= 1 else f for i, f in enumerate(ex.columns)] + [
        col("active", "text")
    ]

    def source(rows, last):
        return [(*record, "yes") for record in rows] + [(*last, "no")]

    versions = pair(c, title, fields, source(ex.earlier, ("extra", "A", 2)), source(ex.later, case))
    spec = dict(ex.choices, where=[dict(column="active", op="eq", value="yes")], exploratory=True)
    results = [c.fit(v, spec) for v in versions]
    for run in results:
        assert run["result"]["counts"] == dict(total=9, selected=8, used=8)
    return results


def incomplete(c):
    for last in [
        ex.earlier[0],
        ("extra", "NA", 2),
        ("NA", "A", 2),
        ("extra", "\u2003", 2),
        (" \t", "A", 2),
    ]:
        a, b = filtered(c, last)
        fallback(c, a, b, "non_unique")
        fallback(c, b, a, "non_unique")
    a, b = filtered(c, ("extra", "B", 2))
    # A change to an excluded visit label removes one identity and adds another.
    matched(
        c,
        a,
        b,
        ex.matched + [(9, None, "removed", "ordinal", 9, None), (None, 9, "added", "ordinal", None, 9)],
    )
    assert c.get("/runs/" + a["id"]) == a
    print(
        "Entire files checked in both directions, including unselected null, whitespace, repeated and changed visits"
    )


def numeric(c):
    def series(rows):
        return [(i, 1 if g == "A" else 2, y) for i, g, y in rows]

    def number(kind):
        schema = [ex.columns[0], col("arm", kind, unit="1"), ex.columns[2]]
        return pair(c, "Numeric visits", schema, series(ex.earlier), series(ex.later))

    def fit(items, labels):
        return [c.fit(v, dict(ex.choices, contrast=labels)) for v in items]

    raw = number("float64")
    floats = fit(raw, ["1.0", "2.0"])
    fallback(c, *floats, "unverified")
    cast = fit(
        [c.transform(v, [dict(op="cast", column="arm", type="decimal", scale=0)]) for v in raw],
        ["1", "2"],
    )
    decimals = fit(number("decimal"), ["1", "2"])
    matched(c, *decimals, ex.matched)
    for a, b in (cast, (cast[0], decimals[1]), (decimals[0], cast[1])):
        fallback(c, a, b, "unverified")
    report = fallback(c, floats[0], decimals[1], "incompatible")
    assert report["skipped"] == [dict(column="arm", reason="type")]
    print("Exact and binary visits, casts on either side, and incompatible definitions checked")


def scope(c, a, b):
    path = ex.endpoint(a, b, study)
    Client(c.host).get(path, expected=401)

    def grant(dataset, *grants):
        issued = c.post(
            "/clients", dict(grants=list(grants), datasets=[dataset], expires=int(time.time()) + 300)
        )
        return Client(c.host, bearer=issued["token"])

    grant(a["dataset"], "run:read").get(path, expected=403)
    grant(c.dataset("Unrelated study"), "run:read", "data:read").get(path, expected=404)
    reader = grant(a["dataset"], "run:read", "data:read")
    matched(reader, a, b, ex.matched)
    c.post("/datasets/" + b["dataset"] + "/revoke")
    reader.get(path, expected=404)
    c.get(path, expected=404)
    print("Anonymous, insufficient, unrelated, scoped and revoked readers checked")


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-visits-") as tmp,
        service(Path(tmp) / "test") as (host, code, _),
    ):
        c = Checked(host, code)
        versions, runs = ex.visits_study(c)
        verify_contract(c, *runs)
        other_designs(c, versions, runs)
        incomplete(c)
        numeric(c)
        scope(c, *runs)
