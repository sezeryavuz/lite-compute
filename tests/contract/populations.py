# SPDX-License-Identifier: Apache-2.0
"""Denominators, missing patterns, categorical boundaries and duplicate keys."""

from client import lab
from domain import col, fit, independent, preview_error, references, source


def study(c):
    groups = ["R", "L", "None", "unused"]
    outcomes = ["no", "yes", "other"]
    rows = [
        ("a", "L", "yes"),
        ("a", "L", "no"),
        ("b", "L", ""),
        ("b", "R", "yes"),
        ("", "R", "yes"),
        ("d", "", "yes"),
        ("e", "None", "no"),
        ("f", "R", ""),
    ]
    columns = [
        col("id", "id", nulls=[""]),
        col("arm", "category", levels=groups, reference="L", nulls=[""]),
        col("flag", "category", levels=outcomes, reference="no", nulls=[""]),
    ]
    v = source(c, rows, columns)
    design = dict(kind="unknown", unitKey="id")
    report = c.fit(
        v, dict(method="profile@1.0.0", columns=["id", "arm", "flag"], group="arm", design=design)
    )["result"]
    p = report["estimates"]
    assert p["records"] == 8 and p["complete"] == 4
    assert p["missing"] == dict(id=1, arm=1, flag=2)
    assert p["distinctUnits"] == 5 and p["duplicates"] == 2 and p["unknownUnitKeys"] == 1
    assert p["byGroup"]["None"]["records"] == p["unknownGroup"]["records"] == 1
    assert p["byGroup"]["L"]["duplicates"] == 1 and p["byGroup"]["R"]["duplicates"] == 0
    assert p["unknownGroup"]["missing"]["arm"] == 1
    group_stats = [p["byGroup"][k] for k in groups]
    summary = [row[key] for key in ("records", "distinctUnits", "unknownUnitKeys") for row in group_stats]
    summary += [row["missing"]["flag"] for row in group_stats]
    assert summary == references["byArm"]
    assert sum(row["n"] for row in p["patterns"]) == 8
    args = dict(response="flag", group="arm", design=design)
    preview_error(c, v, "frequency", "MISSING_REQUIRED", **args)
    result = c.fit(v, dict(method="frequency@1.0.0", **args, missing="available_cases"))["result"]
    assert result["counts"] == dict(total=8, selected=8, used=5)
    assert result["exclusions"]["unknownGroup"]["missing"] == 1
    assert result["exclusions"]["byGroup"]["None"]["used"] == 1
    f = result["estimates"]
    assert f["eligible"] == 5 and f["unknown"] == 3
    assert f["rowMargins"] == {"R": 2, "L": 2, "None": 1, "unused": 0}
    assert f["columnMargins"] == {"yes": 3, "no": 2, "other": 0}
    assert [(v["group"], v["level"]) for v in f["cells"]] == [(x, y) for x in groups for y in outcomes]
    ref = [p[k] for k in ("records", "distinctUnits", "duplicates", "unknownUnitKeys")] + [
        f["eligible"],
        p["complete"],
    ]
    assert ref + [cell["n"] for cell in f["cells"]] == references["missingMargins"]
    for x in f["cells"]:
        n = x["n"]
        row = f["rowMargins"][x["group"]]
        column = f["columnMargins"][x["level"]]
        assert x["total"] == n / 5
        assert x["row"] == (n / row if row else None)
        assert x["column"] == (n / column if column else None)
    missing = source(c, [(1, "R", ""), (2, "", "no")], columns)
    table = fit(c, missing, "frequency", missing="available_cases", **args)
    assert table["eligible"] == 0 and table["unknown"] == 2 and len(table["cells"]) == 12
    assert all(cell[k] is None for cell in table["cells"] for k in ("total", "row", "column"))
    preview_error(
        c,
        missing,
        "wilson",
        "EMPTY",
        response="flag",
        event="no",
        design=independent,
        missing="available_cases",
        where=[dict(column="arm", op="eq", value="R")],
    )
    print(
        "Unknown labels, complete rows, distinct units, margins and undefined proportions match R",
        flush=True,
    )


def patterns(c):
    cols = [col("x" + str(i), "text", nulls=[""]) for i in range(11)]
    # First 1,000 distinct masks are retained. A subsequent repeat of
    # a retained mask increments that mask, even after overflow.
    v = source(
        c, [["" if i & (1 << j) else "x" for j in range(11)] for i in [*range(1024), 0, 1002]], cols
    )
    report = fit(c, v, "profile", columns=[x["id"] for x in cols])
    assert len(report["patterns"]) == 1000
    assert report["overflow"] == 25 and report["complete"] == 2
    assert report["patterns"][0] == dict(n=2, columns=[])
    assert sum(r["n"] for r in report["patterns"]) + report["overflow"] == report["records"] == 1026
    assert report["missing"]["x10"] == 0


def boundaries(c):
    cols = [col("id", "id"), col("outcome", "category", levels=["yes", "no"], reference="no")]
    for n in (0, 8):
        v = source(c, [(i, "yes" if i < n else "no") for i in range(8)], cols)
        e = fit(c, v, "wilson", response="outcome", event="yes", design=independent)
        assert e["events"] == n
        assert e["interval"][n // 8] == n / 8
        assert all(
            abs(a - b) <= 1e-12 for a, b in zip(e["interval"], references["wilson" + str(n)], strict=True)
        )
    three = source(
        c,
        [(i, "yes" if i % 2 else "no", i // 4) for i in range(8)],
        [
            cols[0],
            col("outcome", "category", levels=["yes", "no", "unknown"], reference="no"),
            col("arm", "text"),
        ],
    )
    preview_error(c, three, "wilson", "EVENT", response="outcome", event="yes", design=independent)
    preview_error(c, three, "chi_square", "MARGINS", response="outcome", group="arm", design=independent)
    labels = source(c, [(i, i % 2) for i in range(10001)], [cols[0], col("label", "text")])
    preview_error(c, labels, "frequency", "CATEGORY_LIMIT", response="id")
    pick = [dict(column="id", op="ne", value="10000")]
    t = fit(c, labels, "frequency", response="id", where=pick)
    assert t["eligible"] == len(t["cells"]) == 10000
    preview_error(c, labels, "frequency", "CATEGORY_LIMIT", response="id", group="label")
    raw = [(i, "true" if i % 2 == 0 else "false", "false" if i < 10 else "true") for i in range(20)]
    fields = [col("id", "id"), col("outcome", "bool"), col("arm", "bool")]
    grid = source(c, raw, fields)
    exact = fit(c, grid, "chi_square", response="outcome", group="arm", design=independent)
    assert exact["table"] == [[5, 5], [5, 5]] and exact["cramerV"] == 0 and exact["p"] == 1
    preview_error(
        c,
        source(c, raw[:-1], fields),
        "chi_square",
        "EXPECTED_COUNTS",
        response="outcome",
        group="arm",
        design=independent,
    )
    win = fit(c, grid, "wilson", response="outcome", event="true", design=independent)
    assert win["events"] == 10
    print("1,000 patterns, overflow, Wilson boundaries and category ceilings verified")


if __name__ == "__main__":
    with lab() as c:
        study(c)
        patterns(c)
        boundaries(c)
