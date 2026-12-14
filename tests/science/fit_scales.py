"""Independent two-level regression in extreme units, with exact power-of-two changes."""

# SPDX-License-Identifier: Apache-2.0
import math
from fractions import Fraction as F
from pathlib import Path

# Each tuple is log2 of the predictor and response units relative to
# the input values in the base problem. No production code participates.
CASES = (
    (0, 0),
    (-500, 0),
    (-530, 0),
    (-600, 0),
    (-1021, 0),
    (500, 0),
    (530, 0),
    (600, 0),
    (1023, 0),
    (0, -500),
    (0, -530),
    (0, -538),
    (0, 500),
    (0, 508),
    (-500, 500),
    (500, -500),
    (-530, -530),
    (600, 500),
)
# In these cases a required nonzero value rounds to zero or overflows.
# Refuse the calculation. Neither a perfect fit nor rank loss is justified.
IMPOSSIBLE = ((0, -539), (0, -600), (0, 509), (0, 600), (-1023, 0), (1023, -500))
PERFECT = ((0, 0), (-600, 0), (600, 0), (0, -530), (0, -538), (0, 508))
CONSTANT = ((0, 0), (600, -600), (-600, 500))


def records(px, py, kind="noise"):
    rows = []
    for record in range(8):
        x = -1 if record < 4 else 1
        error = (1 if record % 2 else -1) if kind == "noise" else 0
        y = 2 if kind == "constant" else 2 + 3 * x + error
        rows.append((record, math.ldexp(x, px), math.ldexp(y, py)))
    return rows


def compare(got, expected, exponent=0):
    assert type(got) in (int, float) and math.isfinite(got)
    base = math.ldexp(got, -exponent)
    assert abs(base - expected) <= 1e-12 + 1e-10 * abs(expected), (base, expected)
    if expected:
        assert base != 0


def read():
    text = Path(__file__).with_suffix(".tsv").read_text()
    return {key: list(map(float, x)) for key, *x in (row.split() for row in text.splitlines())}


def check():
    # With four observations at each level, the two group means are
    # -1 and 5. Their midpoint is the intercept, half the gap the slope.
    # The two columns are orthogonal with squared norms eight. Every
    # diagonal of the projection is 1/8 + 1/8. Residuals alternate sign.
    a = read()
    var = F(8, 6)
    h = F(1, 4)
    cook = h / (2 * var * (1 - h) ** 2)
    hc3 = F(8, 64) / (1 - h) ** 2
    assert cook == F(1, 6) and hc3 == F(2, 9)
    for key, expected in {
        "model": [2, 3, 8, 80, F(9, 10), F(53, 60), 6],
        "fitted": [-1] * 4 + [5] * 4,
        "residual": [-1, 1] * 4,
        "leverage": [h] * 8,
        "influence": [cook] * 8,
    }.items():
        for x, y in zip(a[key], expected, strict=True):
            compare(x, float(y))
    for method, sd in [("linear", math.sqrt(var / 8)), ("hc3", math.sqrt(hc3))]:
        for i in (1, 2):
            b, se, z, p, lo, hi = a[method + str(i)]
            compare(b, 1 + i)
            compare(se, sd)
            compare(z, (1 + i) / sd)
            compare((lo + hi) / 2, 1 + i)
            if method == "linear":
                # Student t with six df, integrate the polynomial density
                # of t / sqrt(6+t^2) from the observed point to one.
                u = z / math.sqrt(6 + z * z)
                tail = 1 - 15 / 8 * (u - 2 * u**3 / 3 + u**5 / 5)
            else:
                tail = math.erfc(z / math.sqrt(2))
            compare(p, tail)
    for px, py in CASES:
        for _, x, y in records(px, py):
            assert math.isfinite(x) and math.isfinite(y)
        for exponent, value in [(py - px, 3), (py, 2), (2 * py, 8), (2 * py, 80)]:
            assert math.isfinite(math.ldexp(value, exponent)) and math.ldexp(value, exponent) > 0
    for px, py in IMPOSSIBLE:
        for exponent, value in [(py - px, 3), (2 * py, 8), (2 * py, 80)]:
            try:
                scaled = math.ldexp(value, exponent)
            except OverflowError:
                break
            if scaled == 0:
                break
        else:
            raise AssertionError("Refusal case has no unrepresentable value")
    print("R, exact group effects, HC3, leverage, Cook's distance and unit changes checked")


if __name__ == "__main__":
    check()
