"""Invert tiny-shape CDFs in decimal arithmetic at fixed binary64 probabilities."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

here = Path(__file__).parent
sys.path.insert(0, str(here))
from continuous import beta, gamma

powers = (25, 38, 53, 57)
others = (0.5, 1, 2, 7.125)
exponents = (-234, -511, -975)


def solve(a, b):
    def cdf(x, shift):
        return gamma(x / 2, a, shift) if not b else beta(a * x / (a * x + b), a, b, shift)

    points = []
    for e in exponents:
        prob = float(cdf(D(2) ** e, 512))
        p = D.from_float(prob)
        assert 0 < p < 1
        lo, hi = D(2) ** (e - 16), D(2) ** (e + 16)
        assert cdf(lo, 1024) < p < cdf(hi, 1024)
        for _ in range(132):
            if float(lo) == float(hi):
                break
            mid = (hi + lo) / 2
            if cdf(mid, 1024) < p:
                lo = mid
            else:
                hi = mid
        assert float(lo) == float(hi) and cdf(lo, 512) < p < cdf(hi, 512), (
            a,
            b,
            e,
            hi / lo,
            cdf(lo, 512) - p,
            cdf(hi, 512) - p,
        )
        if b == 1:
            z = p ** (1 / a)
            assert lo < z / ((1 - z) * a) < hi
        points.append([prob, float(lo)])
    return points


def freeze():
    out = {}
    with localcontext() as ctx:
        ctx.prec = 105
        for k in powers:
            a = D(2) ** -k
            out["Chi" + str(k)] = solve(a, None)
            for b in others:
                out[f"F{k}_{b}"] = solve(a, D(b))
    return json.dumps(out, sort_keys=True, indent=2)


if __name__ == "__main__":
    print(freeze())
