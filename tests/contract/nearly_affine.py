"""Report Pearson tests on nearly, but not exactly, collinear measurements."""

# SPDX-License-Identifier: Apache-2.0
import math

from client import lab
from domain import close, col, fit, independent, references, source

REQUEST = dict(columns=["x", "y"], design=dict(independent, bivariateNormal=True), inference=True)
FIELDS = [col("id", "id"), col("x", "int64", unit="1"), col("y", "int64", unit="1")]


def series(c, power, sign, perfect=False):
    points = [(x, e) for e in (-1, 1) for x in (-1, 1)] * 2
    return source(
        c,
        [(i, x, sign * ((2**power) * x + (0 if perfect else e))) for i, (x, e) in enumerate(points)],
        FIELDS,
    )


def verify(e, power, sign):
    r, t, logp, low, high = references["near" + str(power)]
    assert e["df"] == 6 and math.isfinite(e["logP"])
    close(e["logP"], logp, 1e-6)
    close([e["estimate"], e["statistic"]], [sign * r, sign * t])
    assert 0 < abs(e["estimate"]) < 1
    close(e["interval"], [low, high] if sign == 1 else [-high, -low])


def study(c):
    failures = []
    for power in (10, 15, 20, 24, 25, 26):
        for sign in (1, -1):
            try:
                p = fit(c, series(c, power, sign), "pearson", **REQUEST)["pairs"][0]
                verify(p, power, sign)
            except (AssertionError, KeyError, TypeError, ValueError) as err:
                print(power, sign, "failed", str(err)[:130], flush=True)
                failures.append((power, sign))
            else:
                print(power, sign, "matched", flush=True)
    for sign in (1, -1):
        p = fit(c, series(c, 26, sign, True), "pearson", **REQUEST)["pairs"][0]
        close(p["estimate"], sign)
        assert not p.get("interval") and p.get("p") is None and "reason" in p
    assert not failures, failures
    print("12 near-perfect Pearson tests and two perfectly aligned controls passed")


if __name__ == "__main__":
    with lab() as c:
        study(c)
