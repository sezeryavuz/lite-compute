# SPDX-License-Identifier: Apache-2.0
"""Compare against independently generated R, statsmodels and polynomial references."""

import math

from aggregate_grants import study
from client import lab
from domain import close, col, fit, here, independent, preview_error, source


def refs(name):
    return {
        row[0]: list(map(float, row[1:]))
        for line in (here / name).read_text().splitlines()
        if (row := line.split())
    }


secondary = refs("secondary.tsv")


def categorical(c):
    _, r = study(c)
    e = r["result"]["estimates"]
    fields = [e["p"], e["df"]]
    for k in ("expected", "pearsonResiduals", "standardized"):
        for row in e[k]:
            fields.extend(row)
    close(fields, secondary["chiDetails"])
    exact = refs("conditional.tsv")
    args = dict(
        response="flag",
        group="arm",
        contrast=["A", "B"],
        event="yes",
        fixedMargins=True,
        design=independent,
    )
    for key, counts in (
        ("conditional", [1, 9, 11, 3]),
        ("zeroOdds", [0, 8, 5, 3]),
        ("unboundedOdds", [8, 0, 3, 5]),
        ("balanced", [5, 5, 5, 5]),
    ):
        rows = []
        for i, n in enumerate(counts):
            for _ in range(n):
                rows.append((len(rows), "AB"[i // 2], ["yes", "no"][i % 2]))
        v = source(c, rows, [col("id", "id"), col("arm", "text"), col("flag", "text")])
        e = fit(c, v, "fisher", **args)
        assert e["boundary"] == (0 in counts)
        for x, y, z in zip(
            [e["p"], e["estimate"], *e["interval"]], exact[key], secondary[key], strict=True
        ):
            if math.isinf(y):
                assert math.isinf(z) and x == "infinite"
            else:
                close(y, z)
                close(x, y)
        if key == "conditional":
            rev = fit(c, v, "fisher", **dict(args, contrast=["B", "A"]))
            close(rev["p"], e["p"])
            close(rev["estimate"], 1 / e["estimate"])
            close(rev["interval"], [1 / x for x in reversed(e["interval"])])
    print(
        "Chi-square expectations, residuals, four conditional odds and confidence bounds passed",
        flush=True,
    )


def expanded(c):
    ys = [5, 2, 3, 7, 10, 9, 4, 7, 12, 18, 3, 1, 4, 6, 11, 7, 5, 9, 11, 16]
    columns = [
        col("id", "id"),
        col("g", "category", levels=["A", "B"], reference="A"),
        col("x", "int64", unit="s"),
        col("y", "int64", unit="m"),
    ]
    v = source(c, [(n, "AB"[(n // 5) % 2], n % 5 - 2, value) for n, value in enumerate(ys)], columns)
    args = dict(
        design=independent,
        response="y",
        predictors=["x", "g"],
        references={"g": "A"},
        squares=["x"],
        interactions=[["x", "g[B]"]],
    )
    for k in ("linear", "hc3"):
        e = fit(c, v, k, **args)
        terms = e["coefficients"]
        assert [z["term"] for z in terms] == ["Intercept", "x", "g[B]", "x^2", "x*g[B]"]
        close([z["estimate"] for z in terms], secondary["expanded"][:5])
        close(
            [z["se"] for z in terms],
            secondary["expandedHC3"] if k == "hc3" else secondary["expanded"][5:10],
        )
        close([e["r2"], e["sse"]], secondary["expanded"][10:])
    preview_error(c, v, "linear", "REFERENCE", **dict(args, references={"g": "C"}))
    print(
        "Factor contrasts, square and interaction agree with independent R fits and sandwich HC3",
        flush=True,
    )


def trimmed(c):
    values = {"A": [-500, *range(2, 11), 50, 8], "B": [*range(11), 11.5, 80, 900]}
    rows = [(label, y) for label, xs in values.items() for y in xs]
    v = source(
        c,
        [(i, *row) for i, row in enumerate(rows)],
        [col("id", "id"), col("g", "text"), col("y", "decimal", scale=1, unit="mV")],
    )
    e = fit(c, v, "yuen", design=independent, response="y", group="g", contrast=["A", "B"])
    assert e["effectiveSizes"] == [8, 10] and e["statistic"] < 0
    # WRS2 names an absolute statistic. The contrast and interval are signed.
    close([e["estimate"], abs(e["statistic"]), e["df"], e["p"], *e["interval"]], secondary["yuen20"])
    print("Unequal-size trimmed comparison matches WRS2 including both endpoints", flush=True)


if __name__ == "__main__":
    with lab() as c:
        categorical(c)
        expanded(c)
        trimmed(c)
