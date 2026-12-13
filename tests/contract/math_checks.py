# SPDX-License-Identifier: Apache-2.0
import math

from client import lab
from comparisons import rows
from domain import close, col, fit, independent, preview_error, references, source
from models import recipe, schema


def math_checks(c):
    v = source(c, [("0.01",), ("0.03",), ("0.04",)], [col("p", "decimal", scale=2, unit="1")])
    for method in ("holm", "bh"):
        result = fit(
            c,
            v,
            method,
            columns=["p"],
            family="planned",
            hypotheses=["a", "b", "c"],
            dependence="independent",
        )
        close(result["adjusted"], references[method])
    print("multiplicity passed", flush=True)
    values = source(c, [("2",), ("0.75",)], [col("v", "decimal", scale=2, unit="1")])
    families = dict(
        norm=dict(location=1, scale=2),
        t=dict(df=5),
        chisq=dict(df=3),
        f=dict(df1=3, df2=5),
        binom=dict(n=10, probability=0.2),
        pois=dict(mean=2),
    )
    for name, parameters in families.items():
        for i, op in enumerate(("density", "cdf", "survival", "quantile")):
            response = fit(
                c,
                values,
                "distribution",
                response="v",
                distribution=name,
                operation=op,
                parameters=parameters,
                where=[dict(column="v", op="eq", value="0.75" if i == 3 else "2", unit="1")],
            )
            close(response["values"], [references[name][i]])
        print(name, "four distribution operations passed", flush=True)


def negatives(c):
    d = c.dataset("Negative cases")
    collapsed = c.upload(
        d, b"sample,x,z,y\n1,9007199254740992,1,1\n2,9007199254740993,1,2\n3,2,3,4\n4,1,2,3\n", schema
    )
    args = {k: v for k, v in recipe.items() if k not in ("method", "floatReview")}
    preview_error(c, collapsed, "linear", "COLLAPSED_VALUES", **args)
    v = c.upload(d, b"sample,x,z,y\n1,1,1,2\n2,2,2,3\n3,3,3,7\n4,4,4,5\n", schema)
    c.fit(v, recipe, error="RANK_LOSS")
    v = c.upload(d, b"sample,x,z,y\n1,1,1,2\n2,1,2,3\n3,1,3,7\n4,4,4,5\n", schema)
    c.fit(v, {**recipe, "method": "hc3@1.0.1"}, error="LEVERAGE")
    v = c.upload(d, b"sample,x,z,y\n1,1,1,7\n2,2,2,7\n3,2,3,7\n4,4,4,7\n", schema)
    result = c.fit(v, recipe)["result"]
    assert result["estimates"]["r2"] is None and result["estimates"]["coefficients"][0]["se"] is None
    v = rows(c, [("A", i) for i in range(1, 11)] + [("B", i) for i in range(0, 10)])
    yuen = fit(c, v, "yuen", group="g", response="y", contrast=["A", "B"], design=independent)
    close(yuen["estimate"], 1)
    close(yuen["se"], math.sqrt(2 * (2 * 6.25 + 2 * 2.25 + 2 * 0.25 + 4 * 6.25) / 5 / 6))
    t = fit(
        c,
        rows(c, [("A", x) for x in (10, 11, 12)]),
        "one",
        response="y",
        design=independent,
        null=10,
        nullUnit="1",
    )
    close(
        [t["statistic"], t["df"], t["se"], t["p"], t["interval"][0] + 10, t["interval"][1] + 10],
        references["one"],
    )
    print("rank, collapse, leverage, constant response, Yuen and one-sample passed", flush=True)


if __name__ == "__main__":
    with lab() as c:
        negatives(c)
        math_checks(c)
