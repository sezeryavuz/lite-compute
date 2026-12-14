# SPDX-License-Identifier: Apache-2.0
"""Compare independent R and rational reductions with both public paths."""

from fractions import Fraction
from math import sqrt

from ancestry import rows
from client import lab
from domain import close, col, fit, references, source


def aggregate(fn, name="", **options):
    return dict(fn=fn, id=name or fn, column="x", **options)


def group(*items, missing="stop"):
    return dict(op="group", keys=["g"], aggregates=list(items), missing=missing, floatReview=True)


def reductions(c):
    groups = [["0.1", "0.2", "0.4", "0.8"], ["-3.5", "1", "1", "7.5", "13"], ["0.1", "0.2"]]
    data = [(str(g), x) for g, values in enumerate(groups, 1) for x in values]
    v = source(c, data, [col("g", "id"), col("x", "decimal", scale=1, unit="mg/L")])
    step = group(
        *(aggregate(fn) for fn in ("count", "sum", "mean", "min", "max", "median")),
        aggregate("quantile", "p10", probability=0.1),
        aggregate("iqr"),
        aggregate("mad"),
        aggregate("variance"),
        aggregate("sd"),
        aggregate("variance", "var0", ddof=0),
        aggregate("sd", "sd0", ddof=0),
    )
    u = c.transform(v, [step])
    cols = u["table"]["schema"]["columns"]
    assert [x["unit"] for x in cols[1:]] == ["1", *(["mg/L"] * 8), "(mg/L)^2", "mg/L", "(mg/L)^2", "mg/L"]
    page = rows(c, u)
    for g, row in enumerate(page["items"], 1):
        assert row["values"][0] == str(g)
        assert row["groups"][0]["count"] == len(groups[g - 1])
        close([float(x) for x in row["values"][1:]], references[f"reduction{g}"])
    stats = fit(c, v, "describe", response="x", group="g", quantiles=[0.1])["groups"]
    pops = fit(c, v, "moments", response="x", group="g", ddof=0)["groups"]
    for name, m in stats.items():
        close(
            [
                m["n"],
                m["sum"],
                m["mean"],
                m["min"],
                m["max"],
                m["median"],
                *m["quantiles"],
                m["iqr"],
                m["mad"],
                m["variance"],
                m["sd"],
                pops[name]["variance"],
                pops[name]["sd"],
            ],
            references["reduction" + name],
        )
    for wrong in [
        aggregate("variance", ddof=True),
        aggregate("mean", ddof=1),
        aggregate("mad", probability=0.5),
        aggregate("quantile", probability=-1),
        aggregate("quantile", probability=True),
        aggregate("quantile"),
    ]:
        c.transform(v, [group(wrong)], error="AGGREGATE")
    print("13 outputs, three groups, two paths and six invalid choices passed", flush=True)


def empty(c):
    v = source(
        c,
        [("A", 10), ("A", "NA"), ("B", "NA"), ("B", "NA")],
        [col("g", "text"), col("x", "int64", unit="K", nulls=["NA"])],
    )
    c.transform(v, [group(aggregate("mean"))], error="MISSING_REQUIRED")
    c.transform(v, [group(aggregate("sum"), missing="available_cases")], error="ABSOLUTE_TEMPERATURE")
    w = c.transform(
        v,
        [
            group(
                aggregate("count"),
                aggregate("missing"),
                aggregate("mean"),
                aggregate("variance"),
                aggregate("sd", "s0", ddof=0),
                aggregate("mad"),
                missing="available_cases",
            )
        ],
    )
    assert [i["values"] for i in rows(c, w)["items"]] == [
        ["A", "1", "1", 10, None, 0, 0],
        ["B", "0", "2", None, None, None, None],
    ]
    assert [i["unit"] for i in w["table"]["schema"]["columns"][1:]] == [
        "1",
        "1",
        "K",
        "deltaK^2",
        "deltaK",
        "deltaK",
    ]
    history = w["table"]["quality"]["history"][-1]
    assert history["missingByMeasure"] == {"x": 3}
    assert history["undefinedGroups"] == dict(mean=1, variance=2, s0=1, mad=1)
    print(
        "Empty groups, sample divisor, explicit missingness and non-additive quantities passed",
        flush=True,
    )


def cancellation(c):
    ints = [1, 10**17, -(10**17), 2]
    expected = sum(map(Fraction, ints))
    mean = expected / len(ints)
    variance = sum((Fraction(v) - mean) ** 2 for v in ints) / (len(ints) - 1)
    for seq in (ints, list(reversed(ints))):
        v = source(c, [("X", x) for x in seq], [col("g", "id"), col("x", "int64", unit="1")])
        w = c.transform(v, [group(*(aggregate(k) for k in ("sum", "mean", "variance", "sd")))])
        actual = w["table"]["sample"][0][1:]
        close(actual, [float(expected), float(mean), float(variance), sqrt(float(variance))])
        m = fit(c, v, "moments", response="x")["groups"]["all"]
        assert m["sum"] == 3 and m["mean"] == 0.75
        close(m["variance"], float(variance))
    print(
        "Cancellation-resistant totals and variance agree with rational arithmetic in two orders",
        flush=True,
    )


def bounds(c):
    n = 150001
    cols = [col("g", "id"), col("x", "int64", unit="1")]
    v = c.upload(
        c.dataset("Order statistic limits"), b"g,x\n" + b"1,1\n" * n, dict(format="csv", columns=cols)
    )
    c.transform(v, [group(aggregate("median"))], error="VECTOR_LIMIT")
    u = c.transform(v, [group(aggregate("mean"), aggregate("count"))])
    assert u["table"]["sample"] == [["1", 1, str(n)]]
    too_many = source(c, [(i, 1) for i in range(10001)], cols)
    c.transform(too_many, [group(aggregate("count"))], error="GROUP_LIMIT")
    print(
        "150001 rows refuse dense statistics but allow a full count and mean. 10001 groups refused",
        flush=True,
    )


if __name__ == "__main__":
    with lab() as c:
        reductions(c)
        empty(c)
        cancellation(c)
        bounds(c)
