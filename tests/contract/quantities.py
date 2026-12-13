# SPDX-License-Identifier: Apache-2.0
"""Independent dimensional identities and counterexamples."""

import math

from ancestry import rows
from client import lab
from domain import close, col, fit, preview_error, source


def calc(name, expr, floating=False, scale=0):
    return dict(op="derive", id=name, name=name, expr=expr, floatReview=floating, scale=scale)


def ref(k):
    return dict(column=k)


def num(s, unit="1"):
    return dict(literal=s, type="decimal", unit=unit)


def op(name, *args, **kw):
    return dict(op=name, args=list(args), **kw)


def dimensions(c):
    v = source(
        c,
        [(0, 10, 6, 2), (30, 50, 20, 4)],
        [
            col("start", "decimal", unit="°C"),
            col("end", "decimal", unit="°C"),
            col("amount", "decimal", unit="mg/L"),
            col("duration", "decimal", unit="s"),
        ],
    )
    t, f, x, y = map(ref, ["start", "end", "amount", "duration"])
    positive = [
        calc("change", op("sub", f, t)),
        calc("next", op("add", f, ref("change"))),
        calc("prior", op("sub", f, ref("change"))),
        calc("squared", op("pow", x, power=2)),
        calc("recovered", op("sqrt", ref("squared")), True),
        calc("reciprocal", op("div", y, x), True),
        calc("rate", op("div", x, y), True),
        calc("durationCubed", op("pow", y, power=3)),
        calc("logRatio", op("log", op("div", x, x)), True),
        calc("conditional", op("if", op("gt", t, num("0", "°C")), t, f)),
        dict(op="convert", column="start", to="K", scale=2),
        dict(op="convert", column="change", to="deltaK", scale=1),
    ]
    w = c.transform(v, positive)
    cols = w["table"]["schema"]["columns"]
    assert [k.get("unit") for k in cols] == [
        "K",
        "°C",
        "mg/L",
        "s",
        "deltaK",
        "°C",
        "°C",
        "(mg/L)^2",
        "mg/L",
        "s/(mg/L)",
        "mg/L/s",
        "s^3",
        "1",
        "°C",
    ]
    expected = [
        ["273.15", "10", "6", "2", "10.0", "20", "0", "36", 6, 1 / 3, 3, "8", 0, "10"],
        ["303.15", "50", "20", "4", "20.0", "70", "30", "400", 20, 0.2, 5, "64", 0, "30"],
    ]
    assert [r["values"] for r in rows(c, w)["items"]] == expected
    conversion = w["table"]["quality"]["history"][-2]
    assert conversion["conversion"]["°C"] == dict(factor="1", offset="273.15", divisor="1")
    for expr, error in [
        (op("add", t, f), "DIMENSION"),
        (op("pow", t, power=2), "ABSOLUTE_TEMPERATURE"),
        (op("mul", t, y), "ABSOLUTE_TEMPERATURE"),
        (op("add", x, y), "DIMENSION"),
        (op("pow", x, power=4), "POWER"),
        (op("pow", num("0"), power=0), "DOMAIN"),
        (op("sqrt", num("4", "m/s^2")), "DIMENSION"),
        (op("exp", num("-1000")), "DOMAIN"),
        (op("exp", num("1000")), "DOMAIN"),
        (op("log", num("0")), "DOMAIN"),
        (op("sqrt", num("-1")), "DOMAIN"),
        (op("add", x, x, power=0), "RECIPE"),
        (num("1_0"), "LITERAL"),
        (num("1e-39"), "LITERAL"),
        (num("0.123456789012345678901234567890123456789"), "LITERAL"),
        (num("1", "mixed"), "LITERAL"),
        (num("1", "m((/s"), "LITERAL"),
        (dict(literal=True, type="bool", unit="m"), "LITERAL"),
        (op("if", op("lt", x, num("8", "mg/L")), y, x), "DIMENSION"),
    ]:
        c.transform(v, [calc("bad", expr, True)], error=error)
    for cast in [
        dict(type="decimal", unit="K"),
        dict(type="text"),
    ]:
        c.transform(v, [dict(op="cast", column="start", **cast)], error="DIMENSION")
    c.transform(v, [dict(op="cast", column="start", type="int64", scale=2)], error="COLUMN_OPTIONS")
    for s in (
        dict(op="convert", column="start", to="deltaC", scale=2),
        dict(op="convert", column="start", to="mg/L", scale=2),
    ):
        c.transform(v, [s], error="DOMAIN")
    stats = fit(c, v, "describe", response="start")
    assert (
        stats["unit"] == "°C" and stats["varianceUnit"] == "deltaC^2" and stats["spreadUnit"] == "deltaC"
    )
    assert stats["groups"]["all"]["sum"] is None
    for method, args in [("dot", dict(x="start", y="amount")), ("norm", dict(x="start"))]:
        preview_error(c, v, method, "ABSOLUTE_TEMPERATURE", **args)
    print(
        "Affine and multiplicative units, domains, signed powers and strict literals passed", flush=True
    )


def precision(c):
    d = c.dataset("Numeric safeguards")
    for field in ("1e-300", "-1e-300", "1e300"):
        v = c.upload(
            d,
            ("x\n" + field + "\n").encode(),
            dict(format="csv", floatReview=True, columns=[col("x", "float64", unit="1")]),
        )
        c.transform(v, [calc("bad", op("mul", ref("x"), ref("x")), True)], error="DOMAIN")
    v = source(c, [(9007199254740992,), (9007199254740993,)], [col("x", "int64", unit="1")])
    c.transform(v, [calc("bad", op("div", ref("x"), num("1")), True)], error="COLLAPSED_VALUES")
    c.transform(
        v,
        [dict(op="cast", column="x", type="float64", unit="1", floatReview=True)],
        error="COLLAPSED_VALUES",
    )
    c.transform(
        v,
        [dict(op="group", keys=[], floatReview=True, aggregates=[dict(fn="mean", id="avg", column="x")])],
        error="COLLAPSED_VALUES",
    )
    small = source(c, [(1,), (2,)], [col("x", "int64", unit="1")])
    for method, refvalue in [("norm", math.sqrt(5)), ("dot", 5)]:
        e = fit(c, small, method, x="x", **(dict(y="x") if method == "dot" else {}))
        close(e["value"], refvalue)
    print("Overflow, underflow, artificial ties and vector identities passed", flush=True)


if __name__ == "__main__":
    with lab() as c:
        dimensions(c)
        precision(c)
