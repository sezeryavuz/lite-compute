# SPDX-License-Identifier: Apache-2.0
"""Require the same reviewed design and options at preview and execution."""

from client import lab
from domain import col, fit, independent, preview_error, source


def decisions(c):
    columns = [
        col("id", "id", nulls=[""]),
        col("visit", "text"),
        col("g", "text"),
        col("x", "int64", unit="s"),
        col("y", "int64", unit="m"),
        col("rate", "decimal", unit="1", scale=2),
    ]
    rows = [(i, 1 + i % 2, "AB"[i % 2], i, i * i + i % 3, f"0.{i + 1:02}") for i in range(12)]
    v = source(c, rows, columns)
    shared = dict(response="y", group="g", contrast=["A", "B"])
    d = dict(
        independent,
        studyType="assigned",
        frame="All synthetic lots",
        assignment="Rotation by lot",
        target="Finite example",
    )
    req = dict(shared, design=d)
    for kind in ("unknown", "descriptive", "repeated", "clustered", "weighted", "series", "paired"):
        preview_error(c, v, "welch", "DESIGN", **shared, design=dict(d, kind=kind))
    for key, value in [
        ("independent", 1),
        ("allocation", ["unit"]),
        ("allocation", "  "),
        ("assignment", False),
        ("weight", []),
        ("dependent", 0),
        ("cluster", {}),
        ("replicate", True),
        ("block", "g"),
        ("cluster", "id"),
        ("ordered", True),
        ("weight", True),
        ("visit", "visit"),
        ("studyType", "assumed"),
    ]:
        preview_error(c, v, "welch", "DESIGN", **shared, design={**d, key: value})
    for key in ("g", "y", "nonexistent"):
        preview_error(c, v, "welch", "UNIT_KEY", **shared, design=dict(d, unitKey=key))
    preview_error(c, v, "linear", "UNIT_KEY", predictors=["x"], response="y", design=dict(d, unitKey="x"))
    for option, value, code in [
        ("symmetry", True, "RECIPE"),
        ("null", 1, "RECIPE"),
        ("precision", 3, "RECIPE"),
        ("confidence", 0.9, "CONVENTION"),
        ("alternative", "less", "CONVENTION"),
        ("exploratory", "false", "RECIPE"),
        ("commonVariance", True, "VARIANCE"),
    ]:
        preview_error(c, v, "welch", code, **req, **{option: value})
    # A descriptive key is still a measurement when the recipe uses it as one.
    adjacent = source(c, [(2**53,), (2**53 + 1,)], [col("x", "int64", unit="1")])
    preview_error(
        c, adjacent, "norm", "COLLAPSED_VALUES", x="x", design=dict(kind="unknown", unitKey="x")
    )
    preview_error(
        c,
        adjacent,
        "describe",
        "COLLAPSED_VALUES",
        response="x",
        design=dict(kind="unknown", unitKey="x"),
    )
    empty = source(c, [("", *rows[0][1:]), *rows[1:]], columns)
    preview_error(c, empty, "welch", "UNIT_KEY", **req, missing="complete_cases")
    duplicate = source(c, [(0, *row[1:]) for row in rows], columns)
    preview_error(c, duplicate, "welch", "REPEATED_UNIT", **req)
    preview_error(
        c, duplicate, "paired", "DUPLICATE_VISIT", **shared, design=dict(d, kind="paired", visit="g")
    )
    observed = fit(c, duplicate, "moments", response="y", design=dict(d, kind="clustered", cluster="g"))
    assert observed["groups"]["all"]["n"] == 12
    preview_error(c, v, "one", "UNIT", response="y", null="1", nullUnit="s", design=d)
    preview_error(c, v, "one", "REFERENCE", response="y", null=True, nullUnit="m", design=d)
    preview_error(c, v, "one", "REFERENCE", response="y", null="1e-500", nullUnit="m", design=d)
    preview_error(c, v, "covariance", "INFERENCE", columns=["x", "y"], inference=True)
    preview_error(c, v, "spearman", "PERMUTATION_REQUIRED", columns=["x", "y"], inference=True)
    preview_error(c, v, "pearson", "NORMALITY", columns=["x", "y"], inference=True, design=d)
    preview_error(
        c,
        v,
        "pearson",
        "FAMILY",
        columns=["x", "y", "rate"],
        inference=True,
        design=dict(d, bivariateNormal=True),
    )
    model = dict(response="y", predictors=["x", "rate"], design=d)
    for name, value, code in [
        ("squares", ["x", "x"], "SQUARE"),
        ("squares", ["y"], "SQUARE"),
        ("references", {"x": "A"}, "REFERENCE"),
        ("interactions", [["x", "rate"], ["rate", "x"]], "INTERACTION"),
        ("interactions", [["y", "x"]], "INTERACTION"),
    ]:
        preview_error(c, v, "linear", code, **model, **{name: value})
    shadow = source(
        c,
        [(i, i, i + 1) for i in range(7)],
        [col("id", "id"), col("Intercept", "int64", unit="1"), col("y", "int64", unit="1")],
    )
    preview_error(c, shadow, "linear", "TERM_LABEL", response="y", predictors=["Intercept"], design=d)
    assert not c.get("/jobs?dataset=" + v["dataset"])["items"]
    ok = fit(c, v, "welch", **req, exploratory=True, family="external comparison")
    assert ok["direction"] == "A minus B"
    print(
        "Independence, active flags, allocation, missing and duplicate keys, contrast and term refusals passed",
        flush=True,
    )
    return v


def math(c, v):
    for p in ([0, True], [0, 1.01], ["1e999"], ["0.1 "], ".95", [], [[]]):
        preview_error(c, v, "describe", "QUANTILES", response="x", quantiles=p)
    preview_error(c, v, "moments", "DIVISOR", response="x", ddof=True)
    for family, case, code in [
        ("norm", {"location": 1, "scale": 0}, "SCALE"),
        ("norm", {"location": False, "scale": 1}, "PARAMETERS"),
        ("t", {"df": "1e-999"}, "PARAMETERS"),
        ("f", {"df1": 2, "df2": -2}, "PARAMETERS"),
        ("pois", {"mean": 0}, "PARAMETERS"),
        ("binom", {"n": "10.00000000000000001", "probability": 0.2}, "PARAMETERS"),
        ("binom", {"n": 10, "probability": "0.999999999999999999999"}, "PARAMETERS"),
    ]:
        preview_error(
            c,
            v,
            "distribution",
            code,
            distribution=family,
            response="rate",
            operation="quantile",
            parameters=case,
        )
    for op, family, p in [("cdf", "norm", dict(location=0, scale=1)), ("quantile", "t", dict(df=5))]:
        preview_error(
            c,
            v,
            "distribution",
            "UNIT",
            distribution=family,
            response="rate",
            operation=op,
            parameters=p,
            quantileUnit="m",
        )
    preview_error(c, v, "profile", "MISSING_POLICY", missing="complete_cases", columns=["rate"])
    for x, family, op, params, code in [
        ("-1", "chisq", "cdf", {"df": 3}, "SUPPORT"),
        ("1.000000000000000001", "pois", "survival", {"mean": 1}, "SUPPORT"),
        ("3.1", "binom", "density", {"probability": 1, "n": 3}, "SUPPORT"),
        ("0.999999999999999999", "norm", "quantile", {"location": 1, "scale": 1}, "PROBABILITY"),
        ("0", "t", "quantile", {"df": 3}, "PROBABILITY"),
    ]:
        x_table = source(c, [(x,)], [col("p", "decimal", scale=18, unit="1")])
        preview_error(
            c,
            x_table,
            "distribution",
            code,
            response="p",
            distribution=family,
            operation=op,
            parameters=params,
        )
        preview_error(
            c, x_table, "holm", "P_VALUES", columns=["p"], family="predeclared", hypotheses=["h1"]
        )
    raw = dict(columns=["rate"], family="all twelve", hypotheses=list("abcdefghijkl"))
    for key, value in [
        ("family", " "),
        ("hypotheses", ["a", "a"]),
        ("hypotheses", ["a", "b"]),
        ("hypotheses", ["a", " "]),
        ("where", [dict(column="rate", op="notNull")]),
    ]:
        preview_error(c, v, "holm", "FAMILY", **{**raw, key: value})
    preview_error(c, v, "bh", "DEPENDENCE", **raw, dependence="unreviewed")
    preview_error(c, v, "holm", "MISSING_POLICY", **raw, missing="complete_cases")
    assert fit(c, v, "holm", **raw)["size"] == 12
    print("Numerical parameter types, alternatives, probabilities, complete families and units passed")


if __name__ == "__main__":
    with lab() as c:
        math(c, decisions(c))
