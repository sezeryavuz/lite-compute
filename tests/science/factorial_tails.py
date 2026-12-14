"""Balanced design with three two-sided Student tails below the binary64 range."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import sys
from copy import deepcopy
from decimal import Decimal as D
from decimal import localcontext
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tiny import ORACLE_ERROR, PI

df = 120000 - 3
terms = ("Intercept", "x", "z")


def logarithms():
    # For nu=2m+1, B(nu/2, 1/2)=pi*choose(2m,m)/4^m. Expand
    # (1-x)^(-1/2) about zero and integrate termwise on [0,z].
    with localcontext() as ctx:
        ctx.prec = 64
        m = (df - 1) // 2
        a = D(df) / 2
        normalization = D(4**m) / comb(2 * m, m) / PI
        for slope in (10, 2, -3):
            z = D(1) / (1 + slope**2)
            factor, series = D(1), D(1) / a
            for k in range(1, 100):
                factor *= z * (2 * k - 1) / (2 * k)
                term = factor / (k + a)
                series += term
                # Every successive term has ratio below z, at most 1/5.
                if term * z / (1 - z) < series * D("1e-50"):
                    break
            else:
                raise ArithmeticError("Student series did not converge")
            yield a * z.ln() + (normalization * series).ln()


def vectors():
    path = Path(__file__).with_suffix(".tsv")
    return [[D(x) for x in line.split()] for line in path.read_text().splitlines()]


def compare_fit(estimates, *, historical=False):
    expected = "Below binary64 resolution" if historical else "Below normal binary64 range"
    assert estimates["residualDf"] == df
    for row, term, ref in zip(estimates["coefficients"], terms, vectors(), strict=True):
        assert row["term"] == term and row["tail"] == expected and row["p"] is None
        values = [row["estimate"], row["se"], row["statistic"], row["logP"], *row["interval"]]
        for index, (actual, target) in enumerate(zip(values, ref, strict=True)):
            tolerance = D("1e-6") if index == 3 else D("1e-12") + D("1e-10") * abs(target)
            assert type(actual) in (float, int) and math.isfinite(actual)
            assert abs(D(actual) - target) <= tolerance, (term, index, actual, target)


def compare_upgrade(before, after):
    """Require exactly three changed tail strings, no other difference."""
    compare_fit(before, historical=True)
    compare_fit(after)
    copy = deepcopy(before)
    for item in copy["coefficients"]:
        item["tail"] = "Below normal binary64 range"
    assert json.dumps(copy, sort_keys=True, allow_nan=False) == json.dumps(
        after, sort_keys=True, allow_nan=False
    )
    return len(copy["coefficients"])


def damage():
    earlier = dict(residualDf=df, coefficients=[])
    for name, (b, s, t, p, l, h) in zip(terms, vectors(), strict=True):
        earlier["coefficients"].append(
            dict(
                term=name,
                estimate=float(b),
                se=float(s),
                statistic=float(t),
                p=None,
                logP=float(p),
                interval=[float(l), float(h)],
                tail="Below binary64 resolution",
            )
        )
    later = deepcopy(earlier)
    for item in later["coefficients"]:
        item["tail"] = "Below normal binary64 range"
    assert compare_upgrade(earlier, later) == 3
    for field, value in (
        ("tail", "Below binary64 resolution"),
        ("term", "Intercept"),
        ("logP", math.nextafter(later["coefficients"][1]["logP"], 0)),
        ("p", 0),
        ("extra", True),
        ("estimate", False),
    ):
        bad = deepcopy(later)
        bad["coefficients"][1][field] = value
        try:
            compare_upgrade(earlier, bad)
        except AssertionError:
            continue
        raise AssertionError("Unexpected migration difference accepted in " + field)
    for key in ("logP", "statistic", "estimate", "se"):
        pair = deepcopy([earlier, later])
        for fit in pair:
            fit["coefficients"][2][key] += 0.001
        try:
            compare_upgrade(*pair)
        except AssertionError:
            continue
        raise AssertionError("Same incorrect statistic accepted twice")


def coverage(half_width, normalization):
    """Central probability at an interval endpoint, independently of R's qt."""
    # With standard error 1/sqrt(df), z=h²/(1+h²) in I_z(1/2, df/2).
    # Integrate (1-t²) ** (df/2-1) up to sqrt(z). The ratio of
    # successive absolute integrands after k terms is at most
    # max(z, z * df / (2*k)). Integration only decreases this bound.
    z = half_width**2 / (1 + half_width**2)
    assert 0 < z < D("0.00004")
    t = total = D(1)
    for k in range(1, 100):
        t *= z * (k - D(df) / 2) / k
        term = t / (2 * k + 1)
        total += term
        if k >= 5 and abs(term) < D("1e-50"):
            assert z * df / (2 * k) < D("0.5")
            break
    else:
        raise ArithmeticError("Central Student series did not converge")
    return 2 * z.sqrt() * total * normalization


def verify():
    with localcontext() as ctx:
        ctx.prec = 64
        scale = 1 / D(df).sqrt()
        m = (df - 1) // 2
        scale_beta = D(4**m) / comb(2 * m, m) / PI
        for ref, b, logp in zip(vectors(), (10, 2, -3), logarithms(), strict=True):
            coef, se, statistic, tail, low, high = ref
            assert coef == b and abs(se - scale) < D("1e-18")
            assert abs(statistic - b / scale) <= D("1e-12")
            assert abs(tail - logp) < ORACLE_ERROR and logp < -10000
            assert low < coef < high and abs(low + high - 2 * coef) < D("1e-14")
            for width in (coef - low, high - coef):
                assert abs(coverage(width, scale_beta) - D("0.95")) < D("1e-12")
                assert abs(coverage(width * D("1.001"), scale_beta) - D("0.95")) > D("1e-6")
    damage()
    print("Three balanced-design tails and six interval endpoints checked by independent beta series")


if __name__ == "__main__":
    verify()
