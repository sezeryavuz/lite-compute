# SPDX-License-Identifier: Apache-2.0
"""Resolve normal quantiles when scale times score nearly cancels location."""

import math
from decimal import Decimal as D
from decimal import localcontext

from common import need
from scipy import special

ROOT = D(
    "2.506628274631000502415765284811045253006986740609938316629923576342293654607841974946595838378"
)
HALF = D("0.5")
RESOLUTION = "The normal cutoff cannot be resolved after applying location and scale."


def tail(z):
    """Return the smaller tail and density for an unsigned standard score."""
    square = z * z
    pdf = (-square / 2).exp() / ROOT
    if z <= 10:
        # Q(z) = 1/2 - phi(z) (z + z^3/3 + z^5/(3*5) + ...).
        # With 86 digits, subtraction at z=10 leaves over 60 digits.
        term = total = z
        for j in range(1, 400):
            term *= square / (2 * j + 1)
            total += term
            if term < D("1e-75") * total:
                return HALF - pdf * total, pdf
    else:
        # Laplace's continued fraction for the normal Mills ratio.
        # The omitted numerator over its denominator lies between
        # zero and (N+1)/z. Inversion exchanges the endpoints.
        n = 160
        lower, upper = D(0), D(n + 1) / z
        for k in range(n, 0, -1):
            lower, upper = k / (z + upper), k / (z + lower)
        if 0 <= upper - lower < D("1e-54"):
            return pdf / (z + (lower + upper) / 2), pdf
    need(False, "NUMERICAL_FAILURE", RESOLUTION)


def refine(p, score, location, scale):
    """Apply Newton corrections before rounding the translated quantile."""
    with localcontext() as ctx:
        ctx.prec = 86
        target = D.from_float(min(p, 1 - p))
        z = D.from_float(abs(score))
        for _ in range(4):
            need(0 < z < 39, "NUMERICAL_FAILURE", RESOLUTION)
            q, density = tail(z)
            need(0 < q < HALF and density > 0, "NUMERICAL_FAILURE", RESOLUTION)
            correction = (q - target) / density
            if abs(correction) < D("1e-46"):
                scaled = D.from_float(scale)
                result = D.from_float(location) + scaled * (-z if p < 0.5 else z)
                # Require enough significant digits left in the
                # displacement and in the final rounded binary64 value.
                rounded = float(result)
                need(
                    math.isfinite(rounded)
                    and abs(result) > scaled * D("1e-34")
                    and abs(D.from_float(rounded) - result) <= abs(result) * D("1e-11"),
                    "NUMERICAL_FAILURE",
                    RESOLUTION,
                )
                return rounded
            z += correction
    need(False, "NUMERICAL_FAILURE", RESOLUTION)


def cutoff(x, location, scale):
    score = float(special.ndtri(x))
    check = float(special.log_ndtr(-abs(score)))
    expected = math.log(min(x, 1 - x))
    need(
        math.isfinite(score)
        and (score < 0) == (x < 0.5)
        and (score > 0) == (x > 0.5)
        and abs(check - expected) <= 1e-12 * (1 + abs(expected)),
        "NUMERICAL_FAILURE",
    )
    if x == 0.5:
        return location
    if abs(score) < 0.125:
        # Around the median log(Phi(z)) cannot resolve the difference
        # from 1/2. Compare the signed area directly.
        area = math.erf(score / math.sqrt(2)) / 2
        need(abs(area - (x - 0.5)) <= abs(x - 0.5) * 1e-12, "NUMERICAL_FAILURE")
    # The unrounded product may overflow even for a finite result.
    try:
        result = math.fma(scale, score, location)
    except OverflowError:
        need(False, "NUMERICAL_FAILURE", RESOLUTION)
    need(math.isfinite(result), "NUMERICAL_FAILURE", RESOLUTION)
    if not result or abs(result) < abs(location) / 1024:
        return refine(x, score, location, scale)
    return result
