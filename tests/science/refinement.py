"""Exact projections for the centered balanced study, including the rounding boundary."""

# SPDX-License-Identifier: Apache-2.0
import math
from fractions import Fraction as Q
from itertools import product

n = 120000
cells = tuple(product((-1, 1), repeat=3))
copies = n // len(cells)
# Half the shorter of the two distances from either unit residual to
# the next representable value. At the midpoint the even significand wins.
edge = Q(1, 2**54)


def projections(offset):
    """Return X' e for exact and individually rounded residuals."""
    exact = [Q(0)] * 3
    rounded = [Q(0)] * 3
    for x, z, sign in cells:
        y = 2 * x - 3 * z + sign
        residual = y - (offset + 2 * x - 3 * z)
        assert residual == sign - offset
        for j, predictor in enumerate((1, x, z)):
            exact[j] += copies * predictor * residual
            rounded[j] += copies * predictor * Q(float(residual))
    assert exact == [-n * offset, 0, 0]
    return exact, rounded


def neighbors():
    lo = Q(math.nextafter(float(edge), 0))
    hi = Q(math.nextafter(float(edge), 1))
    assert edge - lo == Q(1, 2**107) and hi - edge == Q(1, 2**106)
    for sign in (-1, 1):
        for distance in (edge / 2, lo, edge, hi):
            yield sign * distance


def check():
    assert copies == 15000 and projections(0) == ([0] * 3, [0] * 3)
    # Each group contributes plus and minus residuals. Immediately beyond
    # the edge, only the one toward zero changes, by exactly 2**-53.
    for offset in neighbors():
        exact, rounded = projections(offset)
        assert exact[0] and rounded[1:] == [0, 0]
        if abs(offset) <= edge:
            assert not rounded[0]
        else:
            assert rounded[0] == (n * edge if offset < 0 else -n * edge)
        assert float(10 + offset) == 10.0
    # A discrepancy of this scale alone cannot fail the existing absolute
    # tolerance for this test. Still retain every measured bit in receipts.
    assert 2 * edge < Q(1, 10**12)
    print("All eight cells, exact projections and both sides of the binary64 midpoint verified")


if __name__ == "__main__":
    check()
