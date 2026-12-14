"""Use direct residuals and pairwise distances to check reductions on floating inputs."""

# SPDX-License-Identifier: Apache-2.0
import math
import random
import sys
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import combinations
from pathlib import Path


def reference(x, y):
    a = list(map(Fraction.from_float, x))
    b = list(map(Fraction.from_float, y))
    n = len(x)
    mx, my = sum(a) / n, sum(b) / n
    xx = sum((i - mx) ** 2 for i in a)
    yy = sum((j - my) ** 2 for j in b)
    # Pairwise form of the sample covariance numerator, no sums of products.
    xy = sum((a[i] - a[j]) * (b[i] - b[j]) for i, j in combinations(range(n), 2)) / n
    return mx, my, xx, yy, xy


def expected_root(ratio):
    with localcontext() as context:
        context.prec = 95
        return float((Decimal(ratio.numerator) / Decimal(ratio.denominator)).sqrt())


def trials():
    rng = random.Random(64737)
    for exp in (-1010, -600, -130, 0, 430, 600, 1000):
        for _ in range(12):
            x = [math.ldexp(rng.uniform(-1, 1), exp) for _ in range(9)]
            y = [math.ldexp(rng.uniform(-1, 1), exp) for _ in x]
            # Both distant scales and narrow separations at a large offset.
            yield x, y
            yield x, [math.ldexp(v, -2 * exp) for v in y]
            yield x, [-v for v in x]
            yield x, [v if i else math.nextafter(v, math.inf) for i, v in enumerate(x)]
            yield [math.ldexp(1.0, exp) + math.ldexp(v, -49) for v in x], y


def check():
    cases = [(x, y, reference(x, y)) for x, y in trials()]
    assert len(cases) == 420
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
    from centering import Sample, association, cross_sum, root
    from common import Reject

    for x, y, (mx, my, sx, sy, xy) in cases:
        for a, b in [(x, y), (x[::-1], y[::-1])]:
            first, second = Sample(a), Sample(b)
            assert (first.mean, second.mean, first.ss, second.ss) == (mx, my, sx, sy)
            cross = cross_sum(a, b, first, second)
            assert cross == xy
            r, squared = association(cross, first, second)
            q = xy**2 / (sx * sy)
            want = math.copysign(expected_root(q), -1 if xy < 0 else 1)
            assert abs(r - want) <= math.ulp(want)
            if q == 1:
                assert squared is None and r == want
            else:
                assert squared == q / (1 - q)
                ratio = math.copysign(root(squared), r)
                want = math.copysign(expected_root(q / (1 - q)), want)
                assert abs(ratio - want) <= math.ulp(want)
    for power in (-1074, -1022, -1000, -500, 0, 500, 1000, 1023):
        z = math.ldexp(1.0, power)
        assert root(Fraction.from_float(z) ** 2) == z
    for v in (-1, Fraction(1, 2**2152)):
        try:
            root(v)
        except Reject as e:
            assert e.error["code"] == "NUMERICAL_FAILURE"
        else:
            raise AssertionError("An invalid scale was accepted")
    print(len(cases) * 2, "rational products, correlations and scale ratios checked")


if __name__ == "__main__":
    check()
