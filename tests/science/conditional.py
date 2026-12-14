# SPDX-License-Identifier: Apache-2.0
"""Finite-support conditional odds and central 95% interval, without a solver library."""

from decimal import Decimal as D
from decimal import localcontext
from fractions import Fraction
from math import comb


def bounds(a, b, c, d):
    counts = {
        k: comb(a + c, k) * comb(b + d, a + b - k) for k in range(max(0, a - d), min(a + b, a + c) + 1)
    }
    p = Fraction(sum(v for v in counts.values() if v <= counts[a]), sum(counts.values()))

    # Each likelihood weight is a nonnegative integer times the odds raised
    # to a power. Shift all powers so the smallest exponent is zero.
    def invert(contrast):
        coefficients = [n * contrast(k) for k, n in counts.items()]

        def poly(q):
            total = 0
            for value in reversed(coefficients):
                total = value + q * total
            return total

        lower, upper = D(0), D(1)
        assert poly(lower) < 0
        for _ in range(128):
            if poly(upper) >= 0:
                break
            upper *= 2
        else:
            raise ArithmeticError("No bracketing interval")
        for _ in range(200):
            mid = (lower + upper) / 2
            if poly(mid) > 0:
                upper = mid
            else:
                lower = mid
        assert upper - lower < D("1e-48")
        return (upper + lower) / 2

    bottom = a == min(counts)
    top = a == max(counts)
    odds = D(0) if bottom else D("Infinity") if top else invert(lambda k: k - a)
    lo = D(0) if bottom else invert(lambda k: 40 * (k >= a) - 1)
    hi = D("Infinity") if top else invert(lambda k: 1 - 40 * (k <= a))
    return D(p.numerator) / p.denominator, odds, lo, hi


if __name__ == "__main__":
    with localcontext() as ctx:
        ctx.prec = 80
        for key, table in [
            ("conditional", (1, 9, 11, 3)),
            ("zeroOdds", (0, 8, 5, 3)),
            ("unboundedOdds", (8, 0, 3, 5)),
            ("balanced", (5, 5, 5, 5)),
        ]:
            print(key, " ".join(format(v, ".45g") for v in bounds(*table)), sep="\t")
