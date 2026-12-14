"""Integrate over the smallest and largest observations in a fixed test grid.

Test code only. Use the pinned interpreter. No worker, R, ptukey, Tukey HSD
or studentized-range implementation participates in these calculations.
"""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy import optimize, special

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extrema_targets import close, orders, targets


class Extrema:
    def __init__(self, midpoint_order, width_order):
        assert midpoint_order % 2 == 0
        c, w = special.roots_hermite(midpoint_order)
        # The density of the midpoint conditional on a width is symmetric.
        self.midpoints = c[c > 0] / math.sqrt(2)
        self.weights = w[c > 0] * 2
        self.nodes, self.measure = special.roots_legendre(width_order)

    def density(self, k, widths):
        """Integrate out the midpoint of the extreme observations."""
        factors = k * (k - 1) / (2 * math.pi)
        gaussian = np.exp(-0.25 * widths**2)
        if k == 2:
            return math.sqrt(math.pi) * factors * gaussian
        half = widths[:, None] / math.sqrt(8)
        left, right = self.midpoints - half, self.midpoints + half
        # The other k-2 observations must lie between the extremes.
        inside = (special.erf(right) - special.erf(left)) * 0.5
        assert np.all((0 <= inside) & (inside <= 1))
        conditional = np.sum(self.weights * inside ** (k - 2), axis=1)
        return factors * gaussian * conditional

    def probability(self, k, df, q):
        assert k in range(2, 11) and 2 <= df <= 150000 and 0 <= q <= 16
        # P(range > 22) <= k(k-1)*P(N(0,2)>22). The omitted probability
        # is much smaller than the smallest positive target on this grid.
        assert k * (k - 1) * math.erfc(11) / 2 < 1e-50
        panels = {0, 1, 2, 3, 4, 5, 6, 8, 11, 16, 22}
        if q:
            # For large df, the conditional CDF approaches a step at q.
            # Split on both sides before applying fixed-order quadrature.
            scale = q / math.sqrt(2 * df)
            for m in (-14, -6, -2, 0, 2, 6, 14):
                split = q + m * scale
                if 0 < split < 22:
                    panels.add(split)
        ends = np.array(sorted(panels))
        half = np.diff(ends)[:, None] * 0.5
        widths = (ends[:-1, None] + half * (self.nodes + 1)).ravel()
        weights = (half * self.measure).ravel()
        joint = self.density(k, widths)
        if q:
            # For a given range r, exceedance is equivalent to
            # U < df*(r/q)^2 where U has a chi-square(df) distribution.
            joint *= special.gammainc(df / 2, (df / 2) * (widths / q) ** 2)
        return math.fsum(joint * weights)

    @lru_cache(maxsize=80)
    def critical(self, k, df):
        root, result = optimize.brentq(
            lambda q: self.probability(k, df, q) - 0.05,
            0,
            16,
            xtol=4e-14,
            rtol=1e-15,
            maxiter=64,
            full_output=True,
        )
        assert result.converged
        close(self.probability(k, df, root), 0.05, True)
        return root

    def evaluate(self, case):
        value = self.probability(case.k, case.df, case.q)
        if case.q == 0:
            # Check the integral before using the exact boundary.
            close(value, 1)
            value = 1.0
        critical = self.critical(case.k, case.df)
        case.validate(value, critical)
        return value, critical


def verify():
    grids = [Extrema(*order) for order in orders]
    assert len(grids) == 2
    for k in range(2, 11):
        for grid in grids:
            close(grid.probability(k, 2, 0), 1)
    probabilities, log_tails, cutoffs, endpoints = [], [], [], []
    cases = list(targets())
    for case in cases:
        first, second = (g.evaluate(case) for g in grids)
        close(first[0], second[0], True)
        close(first[1], second[1])
        for probability, critical in (first, second):
            if case.tail < 1e-8:
                log_tails.append(abs(math.log(probability) - math.log(float(case.tail))))
            else:
                probabilities.append(abs(probability - float(case.tail)))
            if case.cutoff is not None:
                cutoffs.append(abs(critical - float(case.cutoff)))
            else:
                half = critical * case.scale
                for sign, wanted in zip((-1, 1), case.endpoints, strict=True):
                    endpoints.append(abs(float(case.effect) + sign * half - float(wanted)))
        if case.label in ("point14", "point17", "point18"):
            print(case.label, first, second)
    assert len(cases) == 42 and len(cutoffs) == 36 and len(endpoints) == 96
    assert len(probabilities) + len(log_tails) == 84
    for name, values in zip(
        ("probabilities", "log tails", "cutoffs", "endpoints"),
        (probabilities, log_tails, cutoffs, endpoints),
        strict=True,
    ):
        print(name, len(values), "maximum absolute difference", max(values))
    print("Both quadratures agreed with the separate finite-df reference on the fixed grid")


if __name__ == "__main__":
    verify()
