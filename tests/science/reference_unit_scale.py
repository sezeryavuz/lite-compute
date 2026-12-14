"""R targets for a unit change checked against equation-level invariants."""

# SPDX-License-Identifier: Apache-2.0
import math
from fractions import Fraction
from pathlib import Path

ref = {
    k: list(map(float, v))
    for k, *v in (
        line.split() for line in Path(__file__).with_name("reference.tsv").read_text().splitlines()
    )
    if k.startswith("ratio")
}


def check(x, y):
    assert math.isfinite(x) and abs(x - y) <= 1e-12 + 1e-10 * abs(y), (x, y)


def run():
    # In each group the sum about its mean is zero. The first
    # squared sum is 60. The second is four times as large.
    # At 20% trimming the symmetric winsorized sums are 26 and 104.
    for kind, effect, variance, df in [
        ("one", 2, Fraction(8, 3), 9),
        ("paired", 3, Fraction(2, 3), 9),
        ("welch", 3, Fraction(10, 3), Fraction(225, 17)),
        ("student", 3, Fraction(10, 3), 18),
        ("yuen", 3, Fraction(13, 3), Fraction(125, 17)),
    ]:
        delta, se, stat, dof, p, lo, hi = ref["ratio" + kind]
        check(delta, effect)
        check(se * se, variance)
        check(stat, effect / math.sqrt(variance))
        check(dof, df)
        check((lo + hi) / 2, effect)
        if kind in ("welch", "student"):
            f, d1, d2, tail = ref["ratio" + ("anova" if kind == "student" else "welch_anova")]
            check(f, stat * stat)
            check(d1, 1)
            check(d2, dof)
            check(tail, p)
    cov, r, t, p, _, _ = ref["ratiopair"]
    check(cov, Fraction(16, 7))
    check(r, 2 / math.sqrt(5))
    check(t, math.sqrt(24))
    # Orthogonal 8-row design with residuals ±1, leverages 1/4.
    intercept, slope, sse, r2, se, stat, tail, low, high = ref["ratiomodel"]
    for got, want in zip(
        [intercept, slope, sse, r2, se, stat, tail, (low + high) / 2],
        [10, 2, 8, r * r, 1 / math.sqrt(6), t, p, 2],
        strict=True,
    ):
        check(got, want)
    print("Nine R checks agree with mean, variance, F, correlation and model identities")


if __name__ == "__main__":
    run()
