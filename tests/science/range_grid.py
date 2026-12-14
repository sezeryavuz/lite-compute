"""Finite-df controls for the disabled all-pairs comparisons.

The default verifies independent fixtures only. --diagnose compares
library functions and exits unsuccessfully on any missed tolerance.
"""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import math
from collections import Counter
from decimal import Decimal
from fractions import Fraction
from itertools import combinations, permutations
from pathlib import Path
from statistics import mean, variance

here = Path(__file__).parent
a = [2, 3, 3, 4, 5, 7]
b = [4, 5, 7, 8, 9, 10, 11, 14]
c = [-2, 0, 1, 2, 3, 4, 5, 6, 7, 8, 10]
groups = {
    "balanced": [list(range(1, 7)), list(range(4, 10)), [10, 11, 12, 13, 14, 16]],
    "unequal": [a, b, c],
    "four": [a, b, c, [-4, -1, 1, 2, 5, 7, 9]],
}


def read_table(name, count, width):
    rows = {}
    for line in (here / name).read_text().splitlines():
        key, *values = line.split("\t")
        assert len(values) == width and key not in rows
        rows[key] = tuple(map(float, values))
        assert all(map(math.isfinite, rows[key]))
    assert len(rows) == count
    return rows


def agrees(x, expected, probability=False):
    if not math.isfinite(x):
        return False
    if probability:
        if not 0 < x <= 1 or not 0 < expected <= 1:
            return False
        if expected < 1e-8:
            return abs(math.log(x) - math.log(expected)) <= 1e-6
    return abs(x - expected) <= 1e-12 + 1e-10 * abs(expected)


def t_bounds(df, squared):
    """Rational bounds for P(T_df > sqrt(squared)) with even df."""
    assert df > 0 and df % 2 == 0 and squared > 0
    m = df // 2
    z = Fraction(df) / (df + squared)
    beta = 2 * math.prod(Fraction(2 * i, 2 * i + 1) for i in range(1, m))
    # Expand (1-t)^(-1/2) on [0,z] in the incomplete beta integral.
    # The next power costs z and both remaining factors decrease.
    term = z**m / (2 * beta * m)
    partial = Fraction(0)
    for j in range(2000):
        partial += term
        term *= z * Fraction((2 * j + 1) * (m + j), (2 * j + 2) * (m + j + 1))
        remainder = term / (1 - z)
        if remainder < Fraction(1, 10**48):
            return partial, partial + remainder
    raise ArithmeticError("rational tail did not converge")


def union_bounds(k, df, q):
    """Bound the union of directed contrasts by one and two events."""
    ordered = k * (k - 1)
    # Shared maximum or minimum, opposite shared coordinate, or no shared
    # coordinate. Reversed pairs cannot both exceed a positive threshold.
    same = opposite = ordered * (k - 2)
    separate = ordered * (k - 2) * (k - 3) // 2
    assert same + opposite + separate + ordered // 2 == math.comb(ordered, 2)
    edges = [tuple(int(i == a) - int(i == b) for i in range(k)) for a, b in permutations(range(k), 2)]
    sums = Counter(
        sum((x + y) ** 2 for x, y in zip(a, b, strict=True)) for a, b in combinations(edges, 2)
    )
    assert sums == Counter({0: ordered // 2, 2: opposite, 4: separate, 6: same})
    low, high = t_bounds(df, Fraction(q * q, 2))
    # If two directed edges both exceed q, their sum exceeds 2q.
    # The three non-degenerate sums have variances 6, 2, 4.
    overlap = sum(
        count * t_bounds(df, Fraction(4 * q * q, var))[1]
        for count, var in ((same, 6), (opposite, 2), (separate, 4))
        if count
    )
    return ordered * low - overlap, ordered * high


def independent(rows, builtin):
    fields = ("estimate", "df", "lower", "upper", "tail")
    points = {f"point{i}" for i in range(1, 19)}
    assert points == set(builtin)
    assert {rows[key][0] for key in points} == set(range(2, 11))
    for key in points:
        k, df, q, p, cut = rows[key]
        assert (k, df, q) == builtin[key][:3]
        assert 0 < p < 1 and cut > 0 and ((q > cut) == (p < 0.05))
    # For k=2, df=2, the absolute t tail at q/sqrt(2) reduces
    # to 1 - q/sqrt(4+q^2). It can be inverted by squaring.
    k, df, q, p, cut = rows["point1"]
    assert (k, df, q) == (2, 2, 3)
    assert agrees(p, 1 - q / math.sqrt(4 + q * q), True)
    assert agrees(cut, 2 * 0.95 / math.sqrt(1 - 0.95**2))
    low, high = union_bounds(2, 2, 3)
    assert (1 - low) ** 2 > Fraction(9, 13) > (1 - high) ** 2
    for index in (17, 18):
        key = "point" + str(index)
        k, df, q, p, _ = rows[key]
        assert k.is_integer() and q.is_integer() and df == 500
        low, high = union_bounds(int(k), int(df), int(q))
        assert 0 < low < Fraction(p) < high
        print(key, "pair-event bounds", float(low), float(high))
    for indices in [[10, 11, 12], [13, 14, 15, 16]]:
        cases = [rows[f"point{i}"] for i in indices]
        assert len({(r[0], r[2]) for r in cases}) == 1
        for left, right in zip(cases, cases[1:]):
            assert left[1] < right[1] and left[3] > right[3] and left[4] > right[4]
    checked = set(points)
    for name, values in groups.items():
        polar = None
        if len(values) == 3:
            suffix = "" if name == "balanced" else "-unequal"
            polar = json.loads((here / ("range" + suffix + ".json")).read_text())
        n = list(map(len, values))
        avg = [mean(map(Fraction, x)) for x in values]
        v = [variance(map(Fraction, x)) for x in values]
        residual = sum(n) - len(n)
        pooled = sum((m - 1) * s for m, s in zip(n, v, strict=True)) / residual
        pooled_cut = []
        for i, j in combinations(range(len(values)), 2):
            x, y = v[i] / n[i], v[j] / n[j]
            welch = (x + y) ** 2 / (x * x / (n[i] - 1) + y * y / (n[j] - 1))
            for kind in ["pooled", "welch"]:
                pair = f"{kind}{j + 1}-{i + 1}"
                key = name + "." + pair
                effect, df, low, high, p = rows[key]
                assert agrees(effect, float(avg[j] - avg[i]))
                assert agrees(df, residual if kind == "pooled" else float(welch))
                assert low < effect < high and agrees((low + high) / 2, effect)
                assert 0 < p <= 1 and (p == 1) == (effect == 0)
                assert (p > 0.05) == (low < 0 < high)
                if kind == "pooled":
                    scale = math.sqrt(float(pooled / n[i] + pooled / n[j]) / 2)
                    pooled_cut.append((high - low) / (2 * scale))
                    assert agrees(pooled_cut[-1], pooled_cut[0])
                if polar:
                    for field, value in zip(fields, rows[key], strict=True):
                        ref = Decimal(polar[pair][field])
                        assert abs(Decimal.from_float(value) - ref) <= Decimal("1e-12") + Decimal(
                            "1e-10"
                        ) * abs(ref)
                checked.add(key)
    assert checked == set(rows)
    print("18 finite-df settings, 60 three-group decimal fields and 24 contrast identities verified")


def diagnose(rows, builtin):
    from scipy import stats

    tested = Counter()
    failed = Counter()

    def check(who, key, x, expected, tail=False):
        tested[who] += 1
        if not agrees(x, expected, tail):
            print(who, key, format(x, ".17g"), format(expected, ".17g"))
            failed[who] += 1

    for key, data in builtin.items():
        k, df, q, p, cut = rows[key]
        _, _, _, sf, direct, root, inf_sf, inf_cut = data
        check("R.p", key, sf, p, True)
        check("R.q", key, direct, cut)
        check("R.root", key, root, cut)
        rv = stats.studentized_range(k, df)
        observed = rv.sf(q)
        quantile = rv.ppf(0.95)
        check("SciPy.p", key, observed, p, True)
        check("SciPy.q", key, quantile, cut)
        if df >= 24999:
            approx = stats.studentized_range(k, math.inf)
            print(
                key,
                "matches infinite df (tail and cutoff)",
                "R",
                sf == inf_sf and direct == inf_cut,
                "SciPy",
                observed == approx.sf(q) and quantile == approx.ppf(0.95),
            )
    for name, values in groups.items():
        for kind in ["pooled", "welch"]:
            f = stats.tukey_hsd(*values, equal_var=kind == "pooled")
            interval = f.confidence_interval(0.95)
            for i, j in combinations(range(len(values)), 2):
                key = f"{name}.{kind}{j + 1}-{i + 1}"
                effect, _, low, high, tail = rows[key]
                for arr, ref, sign, reverse in (
                    (f.statistic, effect, -1, effect),
                    (interval.low, low, -1, high),
                    (interval.high, high, -1, low),
                    (f.pvalue, tail, 1, tail),
                ):
                    check("SciPy." + name, key, arr[j, i], ref, sign == 1)
                    check("SciPy." + name, key + ".reverse", arr[i, j], sign * reverse, sign == 1)
    for who, n in tested.items():
        print(who, failed[who], "missed out of", n)
    if sum(failed.values()):
        raise SystemExit("Numerical differences remain. Keep simultaneous procedures disabled.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnose", action="store_true")
    table = read_table("range-adaptive.tsv", 42, 5)
    reference = read_table("range-builtin.tsv", 18, 8)
    independent(table, reference)
    if parser.parse_args().diagnose:
        diagnose(table, reference)
