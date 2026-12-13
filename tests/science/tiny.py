"""Independent checks on the 14 precomputed small-probability references."""

# SPDX-License-Identifier: Apache-2.0
from decimal import Decimal as D
from decimal import localcontext
from math import comb
from pathlib import Path

# Separate from the 1e-6 log-probability tolerance for the service.
ORACLE_ERROR = D("1e-9")
PI = D("3.141592653589793238462643383279502884197169399375105820974944")


def normal(z2):
    # Two-sided standard normal probability. In the right tail, integration
    # by parts gives alternating upper and lower bounds on the Mills ratio.
    term = scale = D(1)
    for i in range(1, 81):
        term *= -(2 * i - 1) / z2
        scale += term
        if abs(term) < D("1e-40"):
            break
    else:
        raise ArithmeticError("No narrow bracket for the normal tail")
    return ((2 / PI).ln() - z2.ln() - z2) / 2 + scale.ln()


def fixed(a, b, c, d):
    # Integer weights over tables with the same row and column totals.
    total = comb(a + b + c + d, a + b)
    if a == d == 0 and b == c:
        # All interior weights exceed one.
        return 2, D(2).ln() - D(total).ln()

    def weight(x):
        return comb(a + c, x) * comb(b + d, a + b - x)

    weights = [weight(x) for x in range(max(0, a - d), min(a + b, a + c) + 1)]
    assert sum(weights) == total
    threshold = weight(a)
    include = [w for w in weights if w <= threshold]
    return len(include), D(sum(include)).ln() - D(total).ln()


def verify():
    values = {
        k: list(map(D, t))
        for k, *t in (
            line.split() for line in Path(__file__).with_name("reference.tsv").read_text().splitlines()
        )
    }
    checked = set()

    def require(label, first, logp):
        count, ref = values[label]
        assert label not in checked
        assert abs(first - count) < D("1e-12") and abs(logp - ref) <= ORACLE_ERROR, label
        checked.add(label)

    for n in (300, 980, 1200):
        z2 = D(3 * n * n) / (2 * n + 1)
        require(f"rankU{n}", -z2.sqrt(), normal(z2))
    z2 = D(1599)
    require("rankUTied", -z2.sqrt(), normal(z2))
    for n in (500, 1950, 2048):
        z2 = D(3 * n * (n + 1)) / (4 * n + 2)
        require(f"rankSigned{n}", z2.sqrt(), normal(z2))
    a, b = D("500.5"), D("1500.5")
    z2 = 1000 * (a + b) ** 2 / (a * a + b * b)
    require("rankSignedTied", z2.sqrt(), normal(z2))
    for n in (250, 525, 600, 50000):
        require(f"fixed{n}", *fixed(0, n, n, 0))
    require("fixedInterior", *fixed(1, 599, 599, 1))
    require("fixedUnequal", *fixed(3, 930, 589, 11))
    assert len(checked) == 14
    print("Eight log normal tails and six exact integer sums agree with the R references")


if __name__ == "__main__":
    with localcontext() as ctx:
        ctx.prec = 64
        verify()
