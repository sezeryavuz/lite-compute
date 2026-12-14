"""Exact analytic targets for one changed entry in a Spearman pair."""

# SPDX-License-Identifier: Apache-2.0
import json
from decimal import Decimal, localcontext
from fractions import Fraction


def targets(n):
    # S = sum (i - mean)^2 for ranks 1..N. Swap the first two ranks to
    # reduce the cross-product by one. Merging them into one tie subtracts
    # 1/2 from both the cross-product and the second sum of squares.
    s = Fraction(n * (n * n - 1), 12)
    exact = {
        "unchanged": Fraction(1),
        "swapped": ((s - 1) / s) ** 2,
        "tied": (s - Fraction(1, 2)) / s,
    }
    data = {}
    with localcontext() as ctx:
        ctx.prec = 85
        for key, squared in exact.items():
            rho = (Decimal(squared.numerator) / Decimal(squared.denominator)).sqrt()
            data[key] = dict(squared=str(squared), rho=str(rho), perfect=squared == 1)
    return data


if __name__ == "__main__":
    sizes = [6, 47, 4600, 150000, 250000, 400000, 500000, 600000, 1000000]
    print(json.dumps({n: targets(n) for n in sizes}, indent=2, sort_keys=True))
