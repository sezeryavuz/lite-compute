"""Check near-linear Pearson probabilities with separate analytic bounds."""

# SPDX-License-Identifier: Apache-2.0
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

POWERS = [31, 255, 500, 510, 511, 512, 600, 900, 1020, 1022, 1023, 1024, 1074, 1574, 2097]
PI = D("3.141592653589793238462643383279502884197169399375105820974944")
REF = Path(__file__).with_name("reference.tsv")


def check():
    values = {
        row[0]: list(map(D, row[1:]))
        for line in REF.read_text().splitlines()
        if (row := line.split()) and row[0].startswith("rightAngle")
    }
    assert values["rightAnglePowers"] == POWERS
    with localcontext() as ctx:
        ctx.prec = 95
        for df, beta in [(2, D(2)), (3, PI / 2), (6, D(16) / 15)]:
            # The centred vectors have exactly zero mean. The dot product
            # with the perturbation vanishes. The squared sine is z.
            for k, logp in zip(POWERS, values[f"rightAngle{df}"], strict=True):
                weight = D(2) ** k
                z = 1 / (1 + weight**2)
                a = D(df) / 2
                # In the beta integral, bound 1/sqrt(1-u) by its endpoints.
                low = a * z.ln() - (a * beta).ln()
                high = low - (1 - z).ln() / 2
                assert high - low < D("2e-19")
                assert low - D("1e-9") <= logp <= high + D("1e-9"), (k, df, logp)
                if df == 2:
                    # At n=4 the null coefficient is uniform on [-1,1].
                    # Rationalise 1-r before taking the logarithm.
                    length = (1 + weight**2).sqrt()
                    assert abs(logp + (length * (length + weight)).ln()) < D("1e-9")
                # For all cases the Fisher endpoints both round to 1,
                # including the widest interval (n=4, radius < 2).
                edge = weight.ln() - 2
                assert 2 * (-2 * edge).exp() < D(2) ** -54
    print("45 R log tails, decimal beta bounds and all Fisher endpoint roundings checked")


if __name__ == "__main__":
    check()
