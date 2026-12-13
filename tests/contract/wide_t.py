"""Finite Student inputs on both sides of square overflow, including wide tails."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys

from client import lab
from domain import here, method_id
from quantiles import compute, probabilities

sys.path.insert(0, str(here))
from continuous import REF


def check(c):
    failures = []
    x = REF["wideMagnitude"]
    v = probabilities(c, x)
    minus = probabilities(c, [-z for z in x])
    counts = 0
    cutoffs = 0
    for twice in (1, 2, 4, 9, 32):
        df = twice / 2
        tail = REF["wideTail" + str(twice)]
        density = REF["wideDensity" + str(twice)]
        for op, version, reference in (
            ("cdf", minus, tail),
            ("survival", v, tail),
            ("density", v, density),
        ):
            try:
                spec = dict(
                    method=method_id("distribution"),
                    operation=op,
                    distribution="t",
                    floatReview=True,
                    response="target",
                    parameters=dict(df=df),
                )
                result = c.fit(version, spec)["result"]
                for r, expect in zip(result["diagnostics"], reference, strict=True):
                    counts += 1
                    err = abs(r.get("logValue", math.inf) - expect)
                    if expect < math.log(sys.float_info.min):
                        accepted = r["value"] is None and r["reason"] == "Below normal binary64 range"
                    else:
                        accepted = r["value"] and abs(math.log(r["value"]) - expect) <= 1e-6
                    if not accepted or err > 1e-6:
                        failures.append((op, df, r["input"], r["value"], r.get("logValue"), expect))
            except (AssertionError, KeyError) as err:
                failures.append((op, df, "request", str(err)[:120]))
        active = [
            (math.exp(t), -z) for t, z in zip(tail, x, strict=True) if t >= math.log(sys.float_info.min)
        ]
        if active:
            target = [p for p, _ in active]
            try:
                rows = compute(c, probabilities(c, target), "t", dict(df=df))
                for r, (p, q) in zip(rows, active, strict=True):
                    cutoffs += 1
                    if r["input"] != p or abs(r["value"] - q) > 1e-12 + 1e-10 * abs(q):
                        failures.append(("inverse", df, p, r["value"], q))
            except AssertionError as err:
                failures.append(("inverse", df, "request", str(err)[:120]))
        print(df, "df", len(failures), "cumulative problems", flush=True)
    assert not failures, (len(failures), failures[:4])
    assert counts == 150
    print(counts, "tail and density values and", cutoffs, "finite inverse cutoffs verified")


if __name__ == "__main__":
    with lab() as c:
        check(c)
