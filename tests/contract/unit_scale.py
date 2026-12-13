"""Compare effects and dimensionless statistics after a power-of-two unit change."""

# SPDX-License-Identifier: Apache-2.0
import math

from client import lab
from domain import close, col, fit, independent, references


def floating(c, fields, rows):
    raw = ",".join(field["name"] for field in fields) + "\n"
    raw += "".join(",".join(map(str, row)) + "\n" for row in rows)
    return c.upload(
        c.dataset("Change of scale"), raw.encode(), dict(format="csv", columns=fields, floatReview=True)
    )


def column(name):
    return col(name, "float64", unit="1")


def groups(c, scale):
    # The pair keys are repeated. Each row still has a distinct subject
    # key for the separate independent-groups design.
    a = (-4, -3, -2, -1, 0, 0, 1, 2, 3, 4)
    return floating(
        c,
        [col("id", "id"), col("pair", "id"), col("g", "text"), column("y")],
        [
            (i + 10 * j, i, g, scale * (x if j == 0 else 2 * x + 3))
            for j, g in enumerate("AB")
            for i, x in enumerate(a)
        ],
    )


def model(c, scale):
    return floating(
        c,
        [col("id", "id"), column("x"), column("y")],
        [
            (i, x * scale, scale * (10 + 2 * x + e))
            for i, (x, e) in enumerate([(x, e) for e in (-1, 1) for x in (-1, 1)] * 2)
        ],
    )


def contrast(k, e, s):
    close(
        [
            e["estimate"] / s,
            e["se"] / s,
            e["statistic"],
            e["df"],
            e["p"],
            *[v / s for v in e["interval"]],
        ],
        references["ratio" + k],
    )
    if k == "student":
        close(e["d"], 3 / math.sqrt(50 / 3))
    elif k == "paired":
        close(e["dz"], 3 / math.sqrt(20 / 3))
    if k in ("welch", "student", "yuen"):
        for label, mean, variance in [("A", 0, 20 / 3), ("B", 3, 80 / 3)]:
            arm = e["groups"][label]
            close([arm["mean"] / s, arm["variance"] / (s * s), arm["skewness"]], [mean, variance, 0])


def check_model(k, e, s):
    a, b = e["coefficients"]
    close([a["estimate"] / s, b["estimate"], e["sse"] / (s * s), e["r2"]], references["ratiomodel"][:4])
    if k == "linear":
        target = references["ratiomodel"][4:]
    else:
        se = math.sqrt(2) / 3
        z = (references["qNormal"][6] + 3) / 2
        target = [se, 2 / se, math.erfc(3), 2 - z * se, 2 + z * se]
    close([b["se"], b["statistic"], b["p"], *b["interval"]], target)


def cases(c, power, failed):
    s = 2.0**power
    v = groups(c, s)
    shared = dict(design=independent, response="y")

    def observe(data, k, kwargs, callback):
        try:
            actual = fit(c, data, k, **kwargs)
            callback(k, actual, s)
        except (AssertionError, KeyError, TypeError, ValueError) as err:
            print(k, "2^", power, "failed", str(err)[:150], flush=True)
            failed.append((power, k))
        else:
            print(k, "2^", power, "matched", flush=True)

    observe(
        v,
        "one",
        dict(shared, where=[dict(column="g", op="eq", value="B")], null=repr(s), nullUnit="1"),
        contrast,
    )
    for k in ("paired", "student", "welch", "yuen"):
        req = dict(shared, group="g", contrast=["B", "A"])
        if k == "paired":
            req["design"] = dict(independent, kind="paired", visit="g", unitKey="pair")
        if k == "student":
            req["commonVariance"] = True
        observe(v, k, req, contrast)

    def omnibus(k, e, s):
        close([e["statistic"], e["df1"], e["df2"], e["p"]], references["ratio" + k])
        if k == "anova":
            close(e["etaSquared"], 3 / 23)
        for label, mean, variance in [("A", 0, 20 / 3), ("B", 3, 80 / 3)]:
            arm = e["groups"][label]
            close([arm["mean"] / s, arm["variance"] / (s * s)], [mean, variance])

    for k in ("anova", "welch_anova"):
        observe(v, k, dict(shared, group="g", commonVariance=k == "anova"), omnibus)

    w = model(c, s)

    def association(k, e, s):
        p = e["pairs"][0]
        if k == "covariance":
            close(p["estimate"] / (s * s), references["ratiopair"][0])
        else:
            close([p["estimate"], p["statistic"], p["p"], *p["interval"]], references["ratiopair"][1:])

    measure = dict(columns=["x", "y"])
    observe(w, "covariance", measure, association)
    observe(
        w,
        "pearson",
        dict(measure, design=dict(independent, bivariateNormal=True), inference=True),
        association,
    )
    for k in ("linear", "hc3"):
        observe(w, k, dict(shared, predictors=["x"]), check_model)


def test(c):
    failed = []
    for power in (0, 400, -400, 260, -260):
        cases(c, power, failed)
    assert not failed, failed
    print("55 dimensional and standardized comparisons agreed with scaled references")


if __name__ == "__main__":
    with lab() as c:
        test(c)
