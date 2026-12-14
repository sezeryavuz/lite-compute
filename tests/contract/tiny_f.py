"""Invert the closed form for F(1,2) by exact rational arithmetic."""

# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction

from client import lab
from domain import method_id
from quantiles import compute, probabilities

powers = [537, 530, 520, 514, 512, 511, 510]
targets = [2.0 ** (-k) for k in powers]
# F(x)=sqrt(x/(2+x)). The true correction to 2p^2 in these
# examples is smaller than half a unit in the last place.
expected = [float(Fraction(2, 2 ** (2 * k) - 1)) for k in powers]
assert expected == [2.0 ** (1 - 2 * k) for k in powers] and len(set(expected)) == len(expected)
assert Fraction(2, 2 ** (2 * 1074) - 1) < Fraction(1, 2**1074)


def run(c):
    v = probabilities(c, targets)
    rows = compute(c, v, "f", dict(df1=1, df2=2))
    wrong = [
        (p, entry["value"], ref)
        for p, entry, ref in zip(targets, rows, expected, strict=True)
        if entry["value"] != ref
    ]
    print(len(wrong), "wrong F cutoffs out of", len(rows), wrong[:2], flush=True)
    missing = []
    # At the minimum positive input the F and chi-square(1)
    # cutoffs are both strictly below the binary64 domain.
    v = probabilities(c, [2.0**-1074])
    for family, params in [("f", dict(df1=1, df2=2)), ("chisq", dict(df=1))]:
        req = dict(
            method=method_id("distribution"),
            response="target",
            floatReview=True,
            distribution=family,
            operation="quantile",
            parameters=params,
        )
        try:
            c.fit(v, req, "NUMERICAL_FAILURE")
        except AssertionError:
            missing.append(family)
    print("unresolved cutoffs missing the expected refusal", missing, flush=True)
    assert not wrong and not missing


if __name__ == "__main__":
    with lab() as client:
        run(client)
