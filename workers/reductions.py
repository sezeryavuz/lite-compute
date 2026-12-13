# SPDX-License-Identifier: Apache-2.0
"""Exact sums of admitted finite binary64 values and their squared values."""

from math import sqrt

from common import need, real


def rounded(numerator, denominator):
    try:
        value = numerator / denominator
    except OverflowError:
        need(False, "NUMERICAL_FAILURE", "The reduced value overflows. Rescale the measurements.")
    need(
        not numerator or value,
        "NUMERICAL_FAILURE",
        "The reduced value underflows. Rescale the measurements.",
    )
    return value


class Moments:
    __slots__ = ("n", "lo", "hi", "total", "squares", "shift")

    def __init__(self):
        self.n = self.shift = self.total = self.squares = 0
        self.lo = self.hi = None

    def add(self, value):
        x = real(value)
        if self.n == 0:
            self.lo = self.hi = x
        self.n += 1
        self.lo = min(self.lo, x)
        self.hi = max(self.hi, x)
        # Every binary64 denominator is a power of two. Shift both
        # accumulators to the finest scale seen, without rounding.
        p, q = x.as_integer_ratio()
        shift = q.bit_length() - 1
        if shift > self.shift:
            bits = shift - self.shift
            self.total <<= bits
            self.squares <<= 2 * bits
            self.shift = shift
        else:
            p <<= self.shift - shift
        self.total += p
        self.squares += p * p

    def get(self, key, ddof=1):
        if not self.n:
            return None
        if key == "min":
            return self.lo
        if key == "max":
            return self.hi
        if key == "sum":
            return rounded(self.total, 1 << self.shift)
        if key == "mean":
            return rounded(self.total, self.n << self.shift)
        need(key in ("sd", "variance") and type(ddof) is int and ddof in (0, 1))
        if self.n <= ddof:
            return None
        numerator = self.n * self.squares - self.total * self.total
        denominator = (self.n * (self.n - ddof)) << (2 * self.shift)
        value = rounded(numerator, denominator)
        return sqrt(value) if key == "sd" else value


def product_ratio(left, right):
    """Multiply integer numerators and add on a common power-of-two grid."""
    total = shift = 0
    for x, y in zip(left, right, strict=True):
        a, b = float(x).as_integer_ratio()
        c, d = float(y).as_integer_ratio()
        scale = b.bit_length() + d.bit_length() - 2
        if scale > shift:
            total <<= scale - shift
            shift = scale
        total += (a * c) << (shift - scale)
    return total, 1 << shift


def exact_dot(left, right):
    return rounded(*product_ratio(left, right))


def origin(values):
    """Subtract the endpoint nearest zero on narrowly spaced, same-sign data.

    Every value lies within a factor of two of the chosen datum. Sterbenz's
    lemma then ensures that subtraction is exact, including subnormals.
    Choosing by extrema is deterministic under permutations.
    """
    lo, hi = float(values.min()), float(values.max())
    if 0 < lo and hi - lo <= lo / 8:
        return lo
    if hi < 0 and hi - lo <= -hi / 8:
        return hi
    return 0.0
