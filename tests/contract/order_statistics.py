"""Compare both order-statistic paths to rational samples with far-away observations."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
from collections import Counter
from fractions import Fraction as Q

from ancestry import rows
from client import lab
from domain import col, references, source
from order_cases import probabilities, samples
from reductions import aggregate, group

keys = ["median", "mad", "iqr", *("p" + str(i) for i in range(len(probabilities)))]
preparation = group(
    *(aggregate(k) for k in keys[:3]),
    *(aggregate("quantile", k, probability=p) for k, p in zip(keys[3:], probabilities, strict=True)),
)


def dataset(c, reverse, kind="int64"):
    data = [(k, x) for k, v in samples.items() for x in v["source"]]
    if reverse:
        data.reverse()
    options = dict(scale=0) if kind == "decimal" else {}
    v = source(c, data, [col("g", "id"), col("x", kind, unit="m", **options)])
    observed = [r["values"] for r in rows(c, v, "?limit=200")["items"]]
    for (label, text), (g, x) in zip(observed, data, strict=True):
        assert label == g and int(x) == float(text)
        if kind != "float64":
            assert text == x
    return v, data


def analyze(c, v, method):
    return c.fit(
        v, dict(method=method, response="x", group="g", quantiles=probabilities, floatReview=True)
    )


def compare(c, v, data, method, reverse=False):
    prepared = c.transform(v, [preparation])
    if method == "describe@1.0.2":
        assert prepared["transform"]["steps"] == [dict(preparation, orderRule="type7@2")]
        (audit,) = prepared["table"]["quality"]["history"]
        assert audit["version"] == "1.6.0" and audit["orderRule"] == "type7@2"
        assert "unrounded" in audit["convention"] and not prepared.get("reviewSpread")
        if not reverse:
            c.transform(v, [dict(preparation, orderRule="type7@1")], error="SPREAD_REVIEW")
            c.transform(v, [dict(group(aggregate("mean")), orderRule="type7@2")], error="AGGREGATE")
    record = rows(c, prepared, "?limit=200")
    assert len(record["items"]) == len(samples)
    values = {
        row["values"][0]: dict(zip(keys, map(float, row["values"][1:]), strict=True))
        for row in record["items"]
    }
    run = analyze(c, v, method)
    result = run["result"]
    assert result["counts"] == dict(total=len(data), selected=len(data), used=len(data))
    full = list(map(json.loads, c.export(run)[0]["diagnostics.jsonl"].splitlines()))
    preview = result["diagnostics"]
    # Decode measurement fields in the declared binary64 domain. The REST
    # encoder can use an integer-looking shortest decimal for a large float.
    assert full[:40] == [dict(row, value=float(row["value"])) for row in preview]
    diagnostics = sorted(full, key=lambda r: r["record"])
    assert [r["record"] for r in diagnostics] == list(range(1, len(data) + 1))
    by_group = result["estimates"]["groups"]
    assert set(by_group) == set(values) == set(samples)
    mismatches = []
    for g, v in samples.items():
        q = list(map(Q, v["quantiles"]))
        first, middle, third = q[2:7:2]
        expected = dict(
            median=middle, mad=Q(v["mad"]), iqr=Q(v["iqr"]), **dict(zip(keys[3:], q, strict=True))
        )
        stats = by_group[g]
        assert stats["n"] == len(v["source"]) and stats["probabilities"] == probabilities
        if g == "nearby":
            assert [float(expected[k]) for k in ("iqr", "mad")] == references["shiftOrder"][:2]
        available = dict(stats, **dict(zip(keys[3:], stats["quantiles"], strict=True)))
        for route, row in (("group", values[g]), ("describe", available)):
            targets = expected.copy()
            if route == "describe":
                targets.update(
                    q1=first, q3=third, lowerFence=Q(v["fences"][0]), upperFence=Q(v["fences"][1])
                )
            for k, y in targets.items():
                actual = row[k]
                assert type(actual) in (int, float) and math.isfinite(actual)
                actual = float(actual)
                delta = abs(Q(actual) - y)
                if delta > Q(1, 10**12) + Q(1, 10**10) * abs(y) or actual != float(y):
                    mismatches.append((route, g, k, actual, float(y)))
        flags = []
        members = [r for r in diagnostics if r["group"] == g]
        assert len(members) == len(v["source"])
        for i, row in enumerate(members, 1):
            name, x = data[row["record"] - 1]
            assert g == name and int(x) == row["value"] and type(row["outside"]) is bool
            if row["outside"]:
                flags.append(len(v["source"]) + 1 - i if reverse else i)
        assert stats["outside"] == len(flags)
        if sorted(flags) != v["outside"]:
            mismatches.append(("describe", g, "outside", sorted(flags), v["outside"]))
    return run, mismatches


def main():
    errors = []
    with lab() as c:
        method = next(
            m["id"] for m in c.get("/methods?limit=200")["items"] if m["id"].startswith("describe@")
        )
        for kind in ("int64", "decimal", "float64"):
            for reverse in (False, True):
                v, data = dataset(c, reverse, kind)
                run, issues = compare(c, v, data, method, reverse)
                summary = Counter((route, field) for route, g, field, _, _ in issues)
                for route in ("describe", "group"):
                    print(
                        method,
                        kind,
                        "reverse" if reverse else "forward",
                        route,
                        len({g for r, g, *_ in issues if r == route}),
                        "groups with disagreements",
                        {k: n for (r, k), n in summary.items() if r == route},
                        flush=True,
                    )
                if issues:
                    if not errors:
                        print(
                            "First differences",
                            [x for x in issues if x[1] in ("middle_positive1", "boundary_positive1")],
                            flush=True,
                        )
                    errors.extend(issues)
                else:
                    fresh = c.replay(v, c.export(run))
                    assert fresh["result"]["hashes"] == run["result"]["hashes"]
    assert not errors, len(errors)
    print("Fourteen groups on both paths, three numeric types, both orders and six exact replays")


if __name__ == "__main__":
    main()
