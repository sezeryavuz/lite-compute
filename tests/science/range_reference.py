"""An independent three-sample Studentized range calculation.

With three orthogonal normal coordinates, the mean is independent of the
two-dimensional contrast plane. Six equally spaced rays represent signed
pairwise contrasts in this plane. Fold the uniform angle to [0, pi/6].
The range becomes sqrt(2) R cos(angle), with R squared chi-square(2).
Average its exponential tail over the independent chi-square denominator.
Only one smooth integral remains, including for fractional denominator df.
"""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
from decimal import Decimal as D
from decimal import localcontext
from functools import lru_cache
from itertools import combinations

# Freeze computational and cross-implementation criteria independently.
AGREEMENT = D("1e-40")
ROOT_WIDTH = D("1e-48")


def atan_small(x):
    term = x
    total = D(0)
    n = 1
    while abs(term) > D("1e-68"):
        total += term / n
        term *= -x * x
        n += 2
    return total


def cosine(x):
    term = total = D(1)
    for k in range(2, 1000, 2):
        term *= (-x * x) / (k * (k - 1))
        total += term
        if abs(term) < D("1e-68"):
            return total
    raise ArithmeticError("cosine convergence")


def legendre(order, x):
    prev, current = D(1), x
    for k in range(2, order + 1):
        prev, current = current, ((2 * k - 1) * x * current - (k - 1) * prev) / k
    derivative = order * (x * current - prev) / (x * x - 1)
    return current, derivative


def quadrature(order):
    pi = 16 * atan_small(D(1) / 5) - 4 * atan_small(D(1) / 239)
    for k in range(1, order + 1):
        x = cosine(pi * (4 * k - 1) / (4 * order + 2))
        for _ in range(24):
            v, d = legendre(order, x)
            x -= v / d
            if abs(v / d) < D("1e-58"):
                break
        else:
            raise ArithmeticError("Legendre convergence")
        v, d = legendre(order, x)
        assert abs(v) < D("1e-56")
        weight = 1 / ((1 - x * x) * d * d)
        yield weight, 1 / (2 * cosine((x + 1) * pi / 12) ** 2)


def compute(order, columns):
    nodes = list(quadrature(order))
    assert abs(sum(w for w, c in nodes) - 1) < D("1e-54")

    def survival(q, df):
        return sum(w * (1 + q * q * c / df) ** (-df / 2) for w, c in nodes)

    @lru_cache(None)
    def critical(df):
        low, high = D(0), D(32)
        assert survival(high, df) < D(".05")
        for _ in range(200):
            mid = (low + high) / 2
            if survival(mid, df) > D(".05"):
                low = mid
            else:
                high = mid
            if high - low < ROOT_WIDTH:
                return (low + high) / 2
        raise ArithmeticError("critical value convergence")

    sizes = [D(len(col)) for col in columns]
    residual_df = sum(sizes) - 3
    means = [D(sum(v)) / len(v) for v in columns]
    variance = [sum((x - m) ** 2 for x in v) / (len(v) - 1) for m, v in zip(means, columns)]
    pooled = sum((n - 1) * s for n, s in zip(sizes, variance, strict=True)) / residual_df
    pairs = {}
    for i, j in combinations(range(3), 2):
        diff = means[j] - means[i]
        nx, ny = sizes[i], sizes[j]
        a, b = variance[i] / nx, variance[j] / ny
        df_welch = (a + b) ** 2 / (a * a / (nx - 1) + b * b / (ny - 1))
        for method, df, scale in (
            ("pooled", residual_df, (pooled * (1 / nx + 1 / ny) / 2).sqrt()),
            ("welch", df_welch, ((a + b) / 2).sqrt()),
        ):
            half = critical(df) * scale
            pairs[method + str(j + 1) + "-" + str(i + 1)] = dict(
                estimate=diff,
                df=df,
                lower=diff - half,
                upper=diff + half,
                tail=survival(diff / scale, df),
            )
    return pairs


def reference(unequal=False):
    columns = [[1, 2, 3, 4, 5, 6], [4, 5, 6, 7, 8, 9], [10, 11, 12, 13, 14, 16]]
    if unequal:
        columns = [[2, 3, 3, 4, 5, 7], [4, 5, 7, 8, 9, 10, 11, 14], [-2, 0, 1, 2, 3, 4, 5, 6, 7, 8, 10]]
    with localcontext() as ctx:
        ctx.prec = 64
        a = compute(32, columns)
        b = compute(64, columns)
        for pair, result in b.items():
            for key, value in result.items():
                assert abs(value - a[pair][key]) < AGREEMENT
        return {pair: {k: format(v, ".36g") for k, v in result.items()} for pair, result in b.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unequal", action="store_true")
    print(json.dumps(reference(parser.parse_args().unequal), indent=2))
