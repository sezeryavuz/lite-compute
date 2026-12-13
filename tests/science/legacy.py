"""Closed-form targets for 50,000 deterministic pairs in two source layouts."""

# SPDX-License-Identifier: Apache-2.0
import json
from fractions import Fraction
from hashlib import sha256


def expected(n):
    # y = 2x + u. Compute the moments of u by residue class.
    sx = (n - 1) * n // 2
    sxx = (n - 1) * n * (2 * n - 1) // 6
    su = suu = sxu = 0
    for k in [0, 1, 2]:
        count = (n + 2 - k) // 3
        su += count * k
        suu += count * k * k
        sxu += k * (k * count + 3 * count * (count - 1) // 2)
    xx = sxx - Fraction(sx * sx, n)
    xu = sxu - Fraction(sx * su, n)
    uu = suu - Fraction(su * su, n)
    error = uu - xu * xu / xx
    slope = 2 + xu / xx
    intercept = Fraction(su, n) - (slope - 2) * Fraction(sx, n)
    r2 = 1 - error / (4 * xx + 4 * xu + uu)
    core = dict(n=n, intercept=str(intercept), slope=str(slope), sse=str(error), r2=str(r2))
    core["digest"] = sha256(json.dumps(core, separators=(",", ":"), sort_keys=True).encode()).hexdigest()
    return core


if __name__ == "__main__":
    print(json.dumps(expected(50000), indent=2))
