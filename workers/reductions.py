# SPDX-License-Identifier: Apache-2.0
"""Exact sums of admitted finite binary64 values and their squared values."""

from fractions import Fraction
from math import inf, nextafter, sqrt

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


def as_number(value):
    """Convert a final rational estimate once, with the usual range checks."""
    return rounded(value.numerator, value.denominator)


class Ordered:
    """Type 7 on a sorted, nonempty sequence of reviewed binary64 values."""

    __slots__ = ("x", "n")

    def __init__(self, values):
        self.x = values
        self.n = len(values)
        need(self.n > 0, "ROW_COUNT")

    def at(self, index):
        return Fraction.from_float(float(self.x[index]))

    def quantile(self, probability):
        # Keep the binary64 index convention. Do the interpolation before
        # rounding either the location or any differences derived from it.
        position = (self.n - 1) * probability
        left = int(position)
        base = self.at(left)
        if position == left:
            return base
        weight = Fraction.from_float(position - left)
        return base + weight * (self.at(left + 1) - base)

    def mad(self, middle):
        # Around the unrounded centre, the absolute deviations form two
        # sorted lists. Partition their merge at its middle without storing
        # a rational per row. The left list includes the centre for odd n.
        split = (self.n + 1) // 2
        right = self.n - split
        lo, hi = split - right, split
        while lo <= hi:
            i = (lo + hi) // 2
            j = split - i
            last_left = middle - self.at(split - i) if i else -inf
            next_right = self.at(split + j) - middle if j < right else inf
            if last_left > next_right:
                hi = i - 1
                continue
            last_right = self.at(split + j - 1) - middle if j else -inf
            next_left = middle - self.at(split - i - 1) if i < split else inf
            if last_right > next_left:
                lo = i + 1
                continue
            lower = max(last_left, last_right)
            if self.n % 2:
                return lower
            return (lower + min(next_left, next_right)) / 2
        need(False, "NUMERICAL_FAILURE", "The ordered deviations do not have a consistent median.")


def inside_edge(fence, lower):
    """Nearest representable value on or inside an exact fence."""
    point = as_number(fence)
    if lower and point < fence:
        return nextafter(point, inf)
    if not lower and point > fence:
        return nextafter(point, -inf)
    return point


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
