"""Regression results must survive a change of units or fail explicitly."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
from fractions import Fraction

from client import lab
from domain import col, here, independent, method_id

sys.path.insert(0, str(here))
from fit_scales import CASES, CONSTANT, IMPOSSIBLE, PERFECT, compare, read, records


def upload(c, px, py, kind):
    columns = [col("id", "id"), col("x", "float64", unit="s"), col("y", "float64", unit="m")]
    data = "id,x,y\n" + "".join(f"{i},{x},{y}\n" for i, x, y in records(px, py, kind))
    schema = dict(format="csv", columns=columns, floatReview=True)
    return c.upload(c.dataset("Unit change"), data.encode("ascii"), schema)


def spec(method):
    return dict(
        method=method_id(method), response="y", predictors=["x"], design=independent, floatReview=True
    )


def compare_fit(out, method, px, py, kind, base):
    assert out["counts"]["used"] == 8
    fit = out["estimates"]
    noisy = kind == "noise"
    constant = kind == "constant"
    assert fit["unit"] == "m" and fit["rank"] == 2 and fit["residualDf"] == 6
    assert fit["covariance"] == ("HC3" if method == "hc3" else "classical")
    compare(fit["scaledCondition"], 1)
    compare(fit["sse"], 8 if noisy else 0, 2 * py)
    compare(fit["tss"], 80 if noisy else 0 if constant else 72, 2 * py)
    compare(fit["rmse"], 1 if noisy else 0, py)
    compare(fit["residualSD"], math.sqrt(Fraction(4, 3)) if noisy else 0, py)
    if constant:
        assert fit["r2"] is None and fit["adjustedR2"] is None
    else:
        compare(fit["r2"], 0.9 if noisy else 1)
        compare(fit["adjustedR2"], 53 / 60 if noisy else 1)
    assert ("CONSTANT_RESPONSE_R2_UNDEFINED" in out["warnings"]) == constant
    assert ("ZERO_OR_UNRESOLVED_RESIDUAL_VARIANCE" in out["warnings"]) == (not noisy)
    terms = fit["coefficients"]
    assert [(v["term"], v["unit"]) for v in terms] == [("Intercept", "m"), ("x", "m/s")]
    for i, (row, exponent) in enumerate(zip(terms, (py, py - px), strict=True), 1):
        b, se, z, p, lo, hi = base[method + str(i)]
        compare(row["estimate"], 0 if i == 2 and constant else b, exponent)
        if not noisy:
            assert row["se"] is None and row["interval"] is None and "p" not in row
            continue
        compare(row["se"], se, exponent)
        compare(row["statistic"], z)
        compare(row["p"], p)
        if p < 1e-8:
            assert abs(row["logP"] - math.log(p)) <= 1e-6
        compare(row["interval"][0], lo, exponent)
        compare(row["interval"][1], hi, exponent)
    assert len(out["diagnostics"]) == 8 and fit["influences"] == 0
    for j, row in enumerate(out["diagnostics"]):
        assert row["record"] == j + 1
        compare(row["fitted"], 2 if constant else base["fitted"][j], py)
        compare(row["residual"], base["residual"][j] if noisy else 0, py)
        compare(row["leverage"], base["leverage"][j])
        if noisy:
            compare(row["cook"], base["influence"][j])
        else:
            assert row["cook"] is None


def check(c):
    base = read()
    total = bad = 0
    for kind, table in [
        ("noise", CASES),
        ("perfect", PERFECT),
        ("constant", CONSTANT),
        ("refuse", IMPOSSIBLE),
    ]:
        for px, py in table:
            v = upload(c, px, py, "noise" if kind == "refuse" else kind)
            for method in ("linear", "hc3"):
                total += 1
                try:
                    if kind == "refuse":
                        job = c.fit(v, spec(method), error="NUMERICAL_FAILURE")
                        assert not job.get("run")
                    else:
                        result = c.fit(v, spec(method))["result"]
                        compare_fit(result, method, px, py, kind, base)
                except (AssertionError, TypeError, ValueError, KeyError, OverflowError) as err:
                    bad += 1
                    print(method, kind, px, py, type(err).__name__, str(err)[:110], flush=True)
    print("Independent unit checks", total, "differences", bad, flush=True)
    assert total == 66 and not bad


if __name__ == "__main__":
    with lab() as client:
        check(client)
