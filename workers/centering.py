# SPDX-License-Identifier: Apache-2.0
"""Small exact reductions before the distribution functions.

Each series is scanned once for its two integer totals. Use fractions
only for the final summaries and the at most twenty model groups.
"""

import math
from fractions import Fraction

from common import need
from reductions import Moments, product_ratio, rounded


def number(ratio):
    return rounded(ratio.numerator, ratio.denominator)


def root(ratio):
    """Scale by a power of four before rounding a squared quantity."""
    need(ratio >= 0, "NUMERICAL_FAILURE")
    if ratio == 0:
        return 0.0
    n, d = ratio.numerator, ratio.denominator
    exp = (n.bit_length() - d.bit_length()) // 2
    mantissa = (n << max(-2 * exp, 0)) / (d << max(2 * exp, 0))
    result = math.ldexp(math.sqrt(mantissa), exp)
    need(result > 0 and math.isfinite(result), "NUMERICAL_FAILURE", "The scale cannot be represented.")
    return result


class Sample:
    """Exact sample mean and unnormalised centred sum of squares."""

    __slots__ = ("n", "mean", "ss")

    def __init__(self, values):
        a = Moments()
        for value in values:
            a.add(value)
        need(a.n >= 2, "GROUP_SIZE")
        self.n = a.n
        self.mean = Fraction(a.total, a.n << a.shift)
        self.ss = Fraction(a.n * a.squares - a.total * a.total, a.n << (2 * a.shift))

    @classmethod
    def differences(cls, values):
        """Reduce decimal differences inside the exact subtraction context."""
        n = len(values)
        need(n >= 2, "GROUP_SIZE")
        sample = cls.__new__(cls)
        sample.n = n
        sample.mean = Fraction(sum(values)) / n
        sample.ss = Fraction(sum(v * v for v in values)) - n * sample.mean**2
        need(sample.ss >= 0, "NUMERICAL_FAILURE")
        return sample

    @property
    def variance(self):
        return self.ss / (self.n - 1)


def cross_sum(x, y, sx, sy):
    """Subtract mean terms before rounding, even when large products cancel."""
    return Fraction(*product_ratio(x, y)) - sx.mean * sy.mean * sx.n


def association(cross, sx, sy):
    """Return r and the exact squared ratio for a possible test of zero r."""
    total = sx.ss * sy.ss
    need(total > 0, "CONSTANT", "Correlations need variation in both inputs.")
    numerator = cross * cross
    remaining = total - numerator
    need(remaining >= 0, "NUMERICAL_FAILURE")
    sign = -1 if cross < 0 else 1
    if not remaining:
        return float(sign), None
    # Compute the small residual term from the exact centred sums.
    # 1-r² from a rounded coefficient would be ill conditioned.
    # Only an inferential request needs the ratio as a floating value.
    return sign * root(numerator / total), numerator / remaining


def two_sample(left, right, pooled):
    if pooled:
        df = left.n + right.n - 2
        variance = (left.ss + right.ss) / df
        need(variance > 0, "ZERO_SE", "Nonzero finite standard error required.")
        return root(variance / left.n + variance / right.n), df, root(variance)
    return welch(left.variance / left.n, right.variance / right.n, left.n, right.n)


def welch(v1, v2, n1, n2):
    total = v1 + v2
    need(total > 0, "ZERO_SE", "Nonzero finite standard error required.")
    df = total**2 / (v1**2 / (n1 - 1) + v2**2 / (n2 - 1))
    return root(total), number(df), None


def one_way(samples, common):
    """Form the within and between sums separately. Never subtract rounded SS."""
    k = len(samples)
    need(2 <= k <= 20, "GROUP_SIZE")
    n = sum(g.n for g in samples)
    if common:
        mean = sum(g.mean * g.n for g in samples) / n
        between = sum(g.n * (g.mean - mean) ** 2 for g in samples)
        within = sum(g.ss for g in samples)
        need(within > 0, "ZERO_VARIANCE")
        f = (between / (k - 1)) / (within / (n - k))
        return number(f), n - k, number(between / (between + within))
    need(all(g.ss for g in samples), "ZERO_VARIANCE")
    weights = [g.n / g.variance for g in samples]
    total = sum(weights)
    pairs = list(zip(samples, weights, strict=True))
    mean = sum(g.mean * w for g, w in pairs) / total
    delta = sum((1 - w / total) ** 2 / (g.n - 1) for g, w in pairs) / (k * k - 1)
    numerator = sum(w * (g.mean - mean) ** 2 for g, w in pairs) / (k - 1)
    return number(numerator / (1 + 2 * (k - 2) * delta)), number(1 / (3 * delta)), None
