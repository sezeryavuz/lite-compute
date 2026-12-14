# SPDX-License-Identifier: Apache-2.0
"""Compare small-scale reference contrasts after adding a large common datum."""

import math

from ancestry import rows
from client import lab
from domain import col, independent, references, source
from secondary import secondary

DATUM = 2**52
ordinary = dict(response="y", design=independent)
two = dict(ordinary, group="g")
directed = dict(two, contrast=["B", "A"])


def trials(c, reverse, errors):
    def load(rows, fields):
        if reverse:
            rows = rows[::-1]
        return source(c, rows, fields)

    def measure(name, v, ref, args, project):
        try:
            method = versions[name]
            result = c.fit(v, dict(method=method, floatReview=True, **args))["result"]
            n = v["table"]["rows"]
            assert result["counts"] == dict(total=n, selected=n, used=n)
            actual = project(result["estimates"], result["diagnostics"])
            mismatch = []
            for i, (a, b) in enumerate(zip(actual, ref, strict=True)):
                if a is None or not math.isfinite(a) or abs(a - b) > 1e-12 + 1e-10 * abs(b):
                    mismatch.append((i, a, b))
            if mismatch:
                print(
                    name,
                    "reversed" if reverse else "forward",
                    len(mismatch),
                    "differences",
                    mismatch[:2],
                    flush=True,
                )
                errors.append(name)
            else:
                print(name, "reversed" if reverse else "forward", "matched", flush=True)
        except (AssertionError, KeyError, TypeError, ValueError) as error:
            print(name, "did not yield all expected quantities", str(error)[:140], flush=True)
            errors.append(name)

    def num(key):
        return col(key, "int64", unit="1")

    reference = references["shiftAssoc"]
    z = [0, 1, 2, 5, 2, 5, 7, 8]
    v = load(
        [(i, DATUM + i, DATUM + t, i) for i, t in enumerate(z)],
        [col("id", "id"), num("x"), num("y"), num("w")],
    )
    if not reverse:
        for method in catalogue:
            for retired in method["retired"]:
                err = c.post("/versions/" + v["id"] + "/preview", dict(method=retired), expected=422)
                assert err["error"]["code"] == "METHOD"
    measure(
        "describe",
        v,
        references["shiftOrder"],
        dict(response="y"),
        lambda e, d: [e["groups"]["all"][k] for k in ("iqr", "mad", "variance", "sd")],
    )
    measure(
        "covariance", v, reference[:1], dict(columns=["x", "y"]), lambda e, d: [e["pairs"][0]["estimate"]]
    )

    def pearson(e, d):
        p = e["pairs"][0]
        return [p["estimate"], p["p"], *p["interval"]]

    measure(
        "pearson",
        v,
        reference[1:],
        dict(columns=["x", "y"], design=dict(independent, bivariateNormal=True), inference=True),
        pearson,
    )

    step = dict(
        op="group",
        keys=[],
        floatReview=True,
        aggregates=[dict(id=fn, fn=fn, column="y") for fn in ("iqr", "mad")],
    )
    prepared = c.transform(v, [step])
    grouped = list(map(float, rows(c, prepared)["items"][0]["values"]))
    if grouped != references["shiftOrder"][:2]:
        errors.append("grouped")
        print("Grouped IQR and MAD discrepancy", grouped, flush=True)

    def t(e, d):
        return [e["estimate"], e["statistic"], e["df"], e["se"], e["p"], *e["interval"]]

    measure("one", v, references["shiftOne"], dict(ordinary, null=str(DATUM) + ".5", nullUnit="1"), t)

    def model(e, d):
        b = e["coefficients"][1]
        return [
            b["estimate"],
            e["sse"],
            e["r2"],
            b["se"],
            *[r["residual"] for r in (d[::-1] if reverse else d)],
        ]

    for k in ("linear", "hc3"):
        ref = references["shiftLinear"]
        measure(
            k,
            v,
            [*ref[:3], ref[3 if k == "linear" else 4], *ref[5:]],
            dict(ordinary, predictors=["w"]),
            model,
        )

    def arms(a, b):
        return load(
            [
                (i, g, DATUM + t)
                for i, (g, t) in enumerate([*(("A", t) for t in a), *(("B", t) for t in b)])
            ],
            [col("id", "id"), col("g", "text"), num("y")],
        )

    group = arms([0, 1, 2, 3, 5, 8, 13, 19, 20, 30], [5, 6, 8, 9, 13, 14, 17, 18, 19, 21, 22, 29])
    for k, ref in (("welch", "shiftWelch"), ("student", "shiftStudent")):
        measure(k, group, references[ref], dict(directed, commonVariance=k == "student"), t)

    def omnibus(e, d):
        p = [e[key] for key in ("statistic", "df1", "df2", "p")]
        p += [e["groups"][label]["variance"] for label in ("A", "B")]
        if "etaSquared" in e:
            p.append(e["etaSquared"])
        return [*p, *[x["residual"] for x in (d[::-1] if reverse else d)]]

    for k, ref in (("anova", "shiftF"), ("welch_anova", "shiftWelchF")):
        within = references["shiftWithin"]
        if k == "welch_anova":
            within = [*within[:2], *within[3:]]
        measure(
            k,
            group,
            [*references[ref], *within],
            dict(two, commonVariance=k == "anova"),
            omnibus,
        )
    w = arms([-1000, *range(4, 21, 2), 100, 16], [*range(0, 21, 2), 23, 160, 1800])
    effect, stat, df, p, left, right = secondary["yuen20"]
    measure(
        "yuen",
        w,
        [2 * effect, stat, df, p, 2 * left, 2 * right],
        dict(two, contrast=["A", "B"]),
        lambda e, d: [e["estimate"], abs(e["statistic"]), e["df"], e["p"], *e["interval"]],
    )
    dot = load([(DATUM, 3), (1, 1), (-DATUM, 3)], [num("x"), num("y")])
    measure("dot", dot, [1], dict(x="x", y="y"), lambda e, d: [e["value"]])


if __name__ == "__main__":
    with lab() as c:
        catalogue = c.get("/methods?limit=200")["items"]
        versions = {m["id"].split("@")[0]: m["id"] for m in catalogue}
        errors = []
        for backwards in [False, True]:
            trials(c, backwards, errors)
        assert not errors, sorted(set(errors))
        print("All 12 large-datum and cancellation cases matched in both row orders")
