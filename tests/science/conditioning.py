# SPDX-License-Identifier: Apache-2.0
"""Independent threshold classification in exact decimal and rational arithmetic."""

import json
from decimal import Decimal, localcontext
from fractions import Fraction


def thresholds():
    # For balanced signs x and z, the correlation of x and x+d*z
    # is 1/sqrt(1+d^2). Thus the standardized two-column Gram matrix
    # has eigenvalues 1 plus and minus that correlation.
    cases = []
    with localcontext() as ctx:
        ctx.prec = 70
        for digits in (6, 9, 13, 15):
            delta = Decimal(10) ** -digits
            condition = ((1 + delta * delta).sqrt() + 1) / delta
            classification = (
                "RANK_LOSS"
                if 1 / condition <= 8 * Decimal(2) ** (-52)
                else (
                    "ILL_CONDITIONED"
                    if condition > 10**12
                    else "SCALED_CONDITION"
                    if condition > 10**8
                    else "ordinary"
                )
            )
            cases.append({"digits": digits, "condition": str(condition), "class": classification})
    leverage = []
    for limit in (10**6, 10**7):
        # Exact diagonal of the straight-line hat matrix for the final row.
        x = [*range(6), limit]
        center = Fraction(sum(x), len(x))
        score = Fraction(1, len(x)) + (limit - center) ** 2 / sum((v - center) ** 2 for v in x)
        leverage.append(
            {
                "limit": limit,
                "class": "LEVERAGE" if 1 - score <= Fraction(1, 10**12) else "ordinary",
                "gap": str(1 - score),
            }
        )
    return {"conditions": cases, "leverage": leverage}


if __name__ == "__main__":
    print(json.dumps(thresholds(), indent=2))
