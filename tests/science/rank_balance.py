"""Analytical Kruskal–Wallis targets from two-level counts and complementary ranks."""

# SPDX-License-Identifier: Apache-2.0
import json
from decimal import Decimal, localcontext
from fractions import Fraction as F


def expected(h, correction, groups):
    # Three and five groups give even chi-square degrees of freedom.
    assert groups in (3, 5) and h >= 0 and 0 < correction <= 1
    with localcontext() as ctx:
        ctx.prec = 85
        half = Decimal(h.numerator) / Decimal(2 * h.denominator)
        tail = (-half).exp()
        if groups == 5:
            tail *= 1 + half
        return dict(
            statistic=str(h),
            tieCorrection=str(correction),
            df=groups - 1,
            p=str(tail),
            logp=str(tail.ln()),
        )


def binary(sizes, high):
    # For two pooled values, ranks are an affine transformation of
    # the indicator. H is (N-1) times its between / total sum of squares.
    n = sum(sizes)
    k = sum(high)
    assert 0 < k < n
    between = F(0)
    for count, ones in zip(sizes, high, strict=True):
        assert count >= 5 and 0 <= ones <= count
        between += count * (F(ones, count) - F(k, n)) ** 2
    total = F(k * (n - k), n)
    h = (n - 1) * between / total
    tie = F(3 * k * (n - k), n * n - 1)
    if k == 1:
        assert h == F(n, sizes[high.index(1)]) - 1
    return dict(sizes=sizes, high=high, **expected(h, tie, len(sizes)))


def complementary(per_group, swap):
    # Pair the two extremes, then the next two and so on. Their
    # sum is N+1 for every pair, so all three rank means agree.
    assert per_group % 2 == 0
    n = 3 * per_group
    # Exchanging ranks one and two changes two sums by +/-1.
    # The pooled sample variance of ranks 1..N is N(N+1)/12.
    h = F(24 if swap else 0, per_group * n * (n + 1))
    return dict(sizes=[per_group] * 3, swap=swap, **expected(h, F(1), 3))


if __name__ == "__main__":
    cases = dict(
        lone=binary([4096] * 3, [1, 0, 0]),
        identical=binary([4096] * 3, [1, 1, 1]),
        almost=binary([4096] * 3, [2048, 2049, 2048]),
        uneven=binary([7, 19, 37, 67, 870], [1, 0, 0, 0, 0]),
        symmetric=complementary(8192, False),
        adjacent=complementary(8192, True),
        full=binary([50000] * 3, [0, 1, 0]),
    )
    print(json.dumps(cases, sort_keys=True, indent=2))
