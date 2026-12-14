"""Freeze residuals of Gaussian quantiles near a known location.

All inputs are rounded once to binary64. Resolve the unrounded standard
score displacement before scaling the final result. No worker imports.
"""

# SPDX-License-Identifier: Apache-2.0
import json
import math
from decimal import Decimal as D
from decimal import localcontext

# Positive and negative centres exercise both signs of the displacement.
centres = [-37, -20, -9, -7, -5, -3, -2, -1, -0.5, 0.5, 1, 2, 3, 5, 7]


def pi():
    # Machin's identity, alternating terms starting at atan(1/n).
    def atan(n):
        z = D(1) / n
        term = total = z
        for i in range(1, 160):
            term *= -z * z
            total += term / (2 * i + 1)
        return total

    return 16 * atan(5) - 4 * atan(239)


def base(x, root):
    pdf = (-x * x / 2).exp() / root
    if x < -10:
        # Repeated integration by parts. The error is smaller than
        # the first omitted term, with the sign of that term.
        term = total = -1 / x
        for j in range(1, 65):
            term *= (1 - 2 * j) / (x * x)
            total += term
        assert abs(term) < D("1e-52")
        return total * pdf, pdf
    # Directly integrate the alternating series for the exponential.
    term = area = x
    for j in range(1, 530):
        term *= -x * x / (2 * j)
        area += term / (2 * j + 1)
        if abs(term) < D("1e-112"):
            return D(".5") + area / root, pdf
    raise ArithmeticError("Gaussian series did not converge")


def displacement(x, p, cdf, pdf):
    # The local density divided by phi(x) is exp(-xt-t^2/2).
    # Coefficients of g' = -(x+t)g give an antiderivative around x.
    coeff = [D(1), -x]
    for k in range(2, 54):
        coeff.append((-x * coeff[-1] - coeff[-2]) / k)
    coeff = [v / (k + 1) for k, v in enumerate(coeff)]

    def integral(t):
        poly = D(0)
        for v in reversed(coeff):
            poly = poly * t + v
        return poly * t

    target = (D.from_float(p) - cdf) / pdf
    lo, hi = D("-.001"), D(".001")
    assert integral(lo) < target < integral(hi)
    for _ in range(240):
        if float(lo) == float(hi):
            assert float(lo) != 0 and integral(lo) < target < integral(hi)
            return float(lo)
        mid = (lo + hi) / 2
        if integral(mid) < target:
            lo = mid
        else:
            hi = mid
    raise ArithmeticError("Ambiguous displacement")


def freeze():
    items = []
    with localcontext() as ctx:
        ctx.prec = 135
        root = (2 * pi()).sqrt()
        for x in centres:
            cdf, pdf = base(D(x), root)
            p = float(cdf)
            ps = [math.nextafter(p, 0), p, math.nextafter(p, 1)]
            assert 0 < ps[0] < ps[1] < ps[2] < 1
            residuals = [displacement(D(x), q, cdf, pdf) for q in ps]
            assert residuals[0] < residuals[1] < residuals[2] and residuals[0] < 0 < residuals[2]
            items.append(dict(centre=x, probabilities=ps, offsets=residuals))
    return json.dumps(items, sort_keys=True, indent=2)


if __name__ == "__main__":
    print(freeze())
