# SPDX-License-Identifier: Apache-2.0
"""Dictionary order must control comparisons, selection and ranks."""

from decimal import Decimal
from itertools import combinations

from ancestry import rows
from client import lab
from domain import close, col, fit, independent, preview_error, references, source

levels = ["cold", "mild", "hot", "burning"]
values = [[1, 3, 3, 4, 4], [1, 1, 2, 2, 3], [2, 2, 3, 3, 3]]
codes = [levels[i - 1] for group in values for i in group]


def study(c, order=levels, kind="ordered"):
    cases = [(i + 1, "ABC"[i // 5], key, (i + 1)) for i, key in enumerate(codes)]
    return source(
        c,
        cases,
        [
            col("id", "id"),
            col("g", "text"),
            col("severity", kind, levels=order, reference="cold"),
            col("clock", "int64", unit="s"),
        ],
    )


def comparisons(c):
    v = study(c)
    ab = [dict(column="g", op="ne", value="C")]
    shared = dict(response="severity", group="g", design=independent)
    req = dict(shared, contrast=["A", "B"], where=ab)
    u = fit(c, v, "mann_whitney", **req)
    hand = sum((left > right) + 0.5 * (left == right) for left in values[0] for right in values[1])
    assert hand == references["ordinalU"][0] == u["statistic"] == 20
    assert u["estimate"] == 0.8 and u["p"] is None and u["ties"] == 6
    assert "mean" not in u["groups"]["A"]
    assert u["order"] == levels and u["groups"]["A"]["n"] == 5
    rev = fit(c, study(c, list(reversed(levels))), "mann_whitney", **req)
    close(rev["estimate"], 0.2)
    nominal = study(c, kind="category")
    preview_error(c, nominal, "mann_whitney", "UNIT", **req)
    preview_error(c, v, "welch", "UNIT", **req)
    s = fit(c, v, "spearman", where=ab, columns=["severity", "clock"])["pairs"][0]
    close(s["estimate"], references["ordinalRho"][0])
    assert s["ties"] == [6, 0]
    preview_error(c, v, "pearson", "UNIT", columns=["severity", "clock"])
    preview_error(c, v, "covariance", "UNIT", columns=["severity", "clock"])
    r = c.fit(v, dict(method="kruskal@1.0.0", floatReview=True, **shared))
    e = r["result"]["estimates"]
    close([e["statistic"], e["p"]], references["ordinalKW"])
    correction = 1 - sum(codes.count(k) ** 3 - codes.count(k) for k in levels) / (15**3 - 15)
    close(e["tieCorrection"], correction)
    assert e["order"] == levels and e["groups"] == dict(A=5, B=5, C=5)
    diagnostic = r["result"]["diagnostics"]
    assert len(diagnostic) == 15
    for item in diagnostic:
        pos = item["record"] - 1
        assert item["level"] == codes[pos]
        order = levels.index(item["level"]) + 1
        assert item["value"] == order
        close(item["cumulative"], sum(n <= order for n in values[pos // 5]) / 5)
    g = fit(
        c,
        v,
        "profile",
        columns=["severity"],
        where=[dict(column="severity", op="between", bounds=["mild", "burning"])],
    )
    assert g["records"] == 12
    preview_error(
        c,
        nominal,
        "profile",
        "LEVELS",
        columns=["severity"],
        where=[dict(column="severity", op="gt", value="mild")],
    )
    sorted_table = c.transform(v, [dict(op="sort", keys=["severity"])])
    assert [r["values"][2] for r in rows(c, sorted_table)["items"]] == sorted(codes, key=levels.index)
    filtered = c.transform(
        v,
        [
            dict(
                op="filter",
                expr=dict(op="ge", args=[dict(column="severity"), dict(type="text", literal="hot")]),
            )
        ],
    )
    assert filtered["table"]["rows"] == sum(k in levels[2:] for k in codes)
    tiny = source(
        c,
        [(i, "AB"[i % 2], key) for i, key in enumerate(codes)],
        [col("id", "id"), col("g", "text"), col("severity", "ordered", levels=levels, reference="cold")],
    )
    installed = {
        item["id"].split("@")[0]: item["available"]
        for item in c.get("/methods?version=" + tiny["id"])["items"]
    }
    assert installed["mann_whitney"] and installed["kruskal"] and not installed["welch"]
    print(
        "Dictionary ordering in the catalogue, filters, sort, U, Kruskal and Spearman verified",
        flush=True,
    )


def hand_u(c):
    from comparisons import rows as sample

    args = dict(response="y", group="g", design=independent, contrast=["A", "B"])
    data = [("A", i) for i in (1, 3, 4, 7)] + [("B", i) for i in (2, 5, 6, 8)]
    result = fit(c, sample(c, data), "mann_whitney", **args)
    u = result["statistic"]
    ordered = [sum(group) - 10 for group in combinations(range(1, 9), 4)]
    close(result["p"], sum(abs(x - 8) >= abs(u - 8) for x in ordered) / 70)
    for n1, n2, mode in [(12, 12, "exact"), (12, 13, None), (19, 20, None), (20, 20, "asymptotic")]:
        rows = [("A", i) for i in range(n1)] + [("B", n1 + i) for i in range(n2)]
        e = fit(c, sample(c, rows), "mann_whitney", **args)
        assert e["calculation"] == mode and (e["p"] is None) == (mode is None)
    print("All 70 independent allocations and four U method boundaries verified", flush=True)


def paired(c):
    cases = []
    for i, s in enumerate(("0.005", "0.015", "-0.025", "0.035", "-0.045")):
        cases.append((i, "before", Decimal("1000000000000.000") + Decimal(s)))
        cases.append((i, "after", "1000000000000.000"))
    cols = [col("id", "id"), col("visit", "text"), col("v", "decimal", scale=3, unit="mV")]
    v = source(c, cases, cols)
    req = dict(
        response="v",
        group="visit",
        contrast=["before", "after"],
        symmetry=True,
        precision=2,
        design=dict(independent, kind="paired", visit="visit"),
    )
    # Half-even rounding of differences gives 0, 0.02, -0.02, 0.04, -0.04.
    e = fit(c, v, "signed_rank", **req)
    assert e["zeros"] == 1 and e["ties"] == 2 and e["p"] is None
    assert e["positiveRank"] == e["negativeRank"] == 5 and e["estimate"] == 0
    assert e["rounding"] == "half-even" and e["precision"] == 2
    ties = source(
        c,
        [
            (i, visit, "1" if visit == "before" else "0")
            for i in range(3)
            for visit in ("before", "after")
        ],
        cols,
    )
    c.fit(ties, dict(method="signed_rank@1.0.0", floatReview=True, **req), "ALL_TIED")
    print("Full decimal keyed differences precede reviewed rounding and ranking")


if __name__ == "__main__":
    with lab() as c:
        comparisons(c)
        hand_u(c)
        paired(c)
