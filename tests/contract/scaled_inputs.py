"""Test finite distribution calculations with intermediate overflow or underflow."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys

from client import lab
from domain import here, method_id
from quantiles import probabilities

sys.path.insert(0, str(here))
from scaled_limits import chis, inverse_df, large, normal, ratios, ref, size, small


def spec(family, parameters, op):
    return dict(
        method=method_id("distribution"),
        floatReview=True,
        response="target",
        distribution=family,
        operation=op,
        parameters=parameters,
    )


def matches(row, target, logarithmic):
    value = row["value"]
    if not logarithmic:
        return (
            value is not None
            and value != 0
            and math.isfinite(value)
            and abs(value - target) <= 1e-12 + 1e-10 * abs(target)
            and abs(value / target - 1) < 1e-10
        )
    if target < math.log(1e-8) and abs(row.get("logValue", math.inf) - target) > 1e-6:
        return False
    if target < math.log(sys.float_info.min):
        return value is None and row.get("reason") == "Below normal binary64 range"
    return value and abs(math.log(value) - target) < 1e-10


def run(c):
    inputs = [small, large, small + large, normal, ref["normalP"]]
    versions = [probabilities(c, v) for v in inputs]
    failed = total = 0

    def check(index, family, params, operation, key, logarithmic=True):
        nonlocal failed, total
        expected = ref[key]
        total += len(expected)
        try:
            result = c.fit(versions[index], spec(family, params, operation))["result"]
        except AssertionError as error:
            print(key, "refused", len(expected), str(error)[:70], flush=True)
            failed += len(expected)
            return
        bad = []
        for row, x, target in zip(result["diagnostics"], inputs[index], expected, strict=True):
            assert float(row["input"]) == x
            if not matches(row, target, logarithmic):
                bad.append((x, row["value"], row.get("logValue"), target))
        print(key, len(bad), "misses among", len(expected), bad[:1], flush=True)
        failed += len(bad)

    for i, (u, v) in enumerate(ratios, 1):
        shapes = dict(df1=u, df2=v)
        check(0, "f", shapes, "cdf", f"Fleft{i}")
        check(1, "f", shapes, "survival", f"Fright{i}")
        check(2, "f", shapes, "density", f"Fpdf{i}")
    for df in chis:
        check(0, "chisq", dict(df=df), "cdf", f"Cleft{int(4 * df)}")
        check(0, "chisq", dict(df=df), "density", f"Cpdf{int(4 * df)}")
    for df in inverse_df:
        check(0, "f", dict(df1=df, df2=2), "quantile", f"Fcut{df}", False)
    scaled = dict(location=str(size), scale=str(size))
    for op, field in [("cdf", "normalCdf"), ("survival", "normalSf"), ("density", "normalPdf")]:
        check(3, "norm", scaled, op, field, op == "density")
    check(4, "norm", scaled, "quantile", "normalCut", False)
    print(failed, "misses in", total, flush=True)
    assert total == 463 and not failed


if __name__ == "__main__":
    with lab() as client:
        run(client)
