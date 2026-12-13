"""Standalone checks of inverse probabilities and discrete step neighbours."""

# SPDX-License-Identifier: Apache-2.0
import math
from bisect import bisect_left
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path


def binomial(n, probability):
    # Enumerate all masses using integer arithmetic on the reviewed binary64
    # parameter. Keep the cumulative weights exact up to the comparison.
    a, b = probability.as_integer_ratio()
    denominator = b**n
    cumulative = 0
    result = []
    for k in range(n + 1):
        cumulative += math.comb(n, k) * a**k * (b - a) ** (n - k)
        result.append(Fraction(cumulative, denominator))
    assert cumulative == denominator
    return result


def poisson(rate, precision=112):
    # Independently sum exp(-rate) rate^k / k! through the largest
    # representable interior target. Use a second precision as a check.
    with localcontext() as ctx:
        ctx.prec = precision
        mu = Decimal.from_float(rate)
        factor = (-mu).exp()
        cumulative = Decimal(0)
        result = []
        for k in range(512):
            cumulative += factor * mu**k / math.factorial(k)
            result.append(cumulative)
            if cumulative > Decimal(1) - Decimal("1e-24"):
                return result
    raise ArithmeticError("Incomplete Poisson sum")


def neighbours(steps):
    # Use binary64 on both sides of a jump, including the jump itself
    # when representable. bisect_left chooses the first qualifying count.
    grid = set()
    for cutoff in steps:
        p = float(cutoff)
        if 0 < p < 1:
            grid.update((math.nextafter(p, 0), p, math.nextafter(p, 1)))
    targets = sorted(p for p in grid if 0 < p < 1)
    return targets, [bisect_left(steps, type(steps[0]).from_float(p)) for p in targets]


def discrete():
    for n, p in ((1, 0.5), (16, 0.5), (23, 0.25), (30, 0.1), (48, 0.75), (200, 0.5)):
        yield "binom", dict(n=n, probability=p), *neighbours(binomial(n, p))
    for mu in (0.5, 2.5, 17.5, 100.0):
        first = neighbours(poisson(mu))
        assert first == neighbours(poisson(mu, 160))
        yield "pois", dict(mean=mu), *first


def check_r():
    ref = {
        key: list(map(float, values))
        for key, *values in (
            line.split() for line in Path(__file__).with_name("reference.tsv").read_text().splitlines()
        )
    }
    b = binomial(19, 0.25)
    s = poisson(2.5)
    for i, p in enumerate(ref["probGrid"]):

        def confirm(name, value):
            expected = ref["q" + name][i]
            assert abs(expected - value) <= 1e-12 + 1e-10 * abs(expected), (name, p)

        confirm("Student", (2 * p - 1) / math.sqrt(2 * p * (1 - p)))
        confirm("Ratio", p / (1 - p))
        confirm("Chi", -2 * math.log1p(-p))
        z = (ref["qNormal"][i] + 3) / 2
        assert abs(math.log(math.erfc(abs(z) / math.sqrt(2)) / 2) - math.log(min(p, 1 - p))) < 1e-10
        assert ref["qBinomial"][i] == bisect_left(b, Fraction.from_float(p))
        assert ref["qPoisson"][i] == bisect_left(s, Decimal.from_float(p))
    print("Six R quantile grids agree with analytic inverses, direct sums and normal tails")


if __name__ == "__main__":
    check_r()
    cases = list(discrete())
    assert all(len(q) == len(answers) > 2 for _, _, q, answers in cases)
    print(sum(len(q) for _, _, q, _ in cases), "cutoffs around binomial and Poisson jumps")
