"""Check inverse distributions with independent decimal integrals.

No application code, NumPy, SciPy or R process needed. The checked R
output includes both the direct qf and a tail-specific qbeta result.
"""

# SPDX-License-Identifier: Apache-2.0
import math
from decimal import Decimal as D
from decimal import localcontext
from functools import lru_cache
from pathlib import Path

REF = {
    label: [float(x) for x in values]
    for label, *values in (
        line.split() for line in Path(__file__).with_name("reference.tsv").read_text().splitlines()
    )
}
P = REF["invertGrid"]
RATIOS = {"F": (2, 2), "Ratio": (12, 2), "Reverse": (2, 12), "Finite": (7.5, 13.5)}
STUDENTS = {"Cauchy": 1, "Student": 2, "T": 4.5}
TINY_DF = {"tinyT9": 4.5, "tinyT32": 16, "tinyT200": 100, "tinyT2048": 1024}
CHIS = {"Chi": 2, "Shape": 5.5}
PI = D("3.141592653589793238462643383279502884197169399375105820974944")
# The first eight Stirling corrections in ascending powers of 1/x.
TERMS = ((1, 12), (-1, 360), (1, 1260), (-1, 1680), (1, 1188), (-691, 360360), (1, 156), (-3617, 122400))


@lru_cache(None)
def log_gamma(a, shift):
    """Recurrence, then DLMF 5.11.1. For x>=64 the next term is below 4e-32."""
    x = a + shift
    prod = math.prod(a + j for j in range(shift))
    correction = sum(D(m) / d / x ** (2 * i + 1) for i, (m, d) in enumerate(TERMS))
    return (x - D(".5")) * x.ln() - x + (2 * PI).ln() / 2 + correction - prod.ln()


def beta(x, a, b, shift):
    # Integrate t^(a-1) (1-t)^(b-1) by expanding only the second
    # factor. All fixed arguments below are safely away from x=1.
    assert 0 < x < D(".90")
    coefficient = D(1)
    ans = 1 / a
    for j in range(1, 1600):
        coefficient *= (j - b) * x / j
        term = coefficient / (j + a)
        ans += term
        if abs(term) < D("1e-53"):
            normal = log_gamma(a + b, shift) - log_gamma(a, shift) - log_gamma(b, shift)
            return (a * x.ln() + normal).exp() * ans
    raise ArithmeticError("Incomplete beta series")


def gamma(x, a, shift):
    # Lower regularized gamma, positive expansion from DLMF 8.7.1.
    assert 0 < x < 100
    term = ans = D(1)
    for k in range(1, 500):
        term *= x / (a + k)
        ans += term
        if term < D("1e-54"):
            return ans * (a * x.ln() - x - log_gamma(a + 1, shift)).exp()
    raise ArithmeticError("Incomplete gamma series")


def log_tail(key, q, upper, shift=64):
    """Natural log of the requested side. Input is the candidate cutoff."""
    if key == "Norm":
        return math.log(math.erfc((q if upper else -q) / math.sqrt(2)) / 2)
    with localcontext() as ctx:
        ctx.prec = 70
        x = D.from_float(float(q))
        if key in CHIS:
            p = gamma(x / 2, D(CHIS[key]) / 2, shift)
            if upper:
                p = 1 - p
        elif key in STUDENTS or key in TINY_DF:
            if abs(x) < D("1e-12"):
                return -math.log(2)
            v = D(STUDENTS[key] if key in STUDENTS else TINY_DF[key])
            p = beta(v / (v + x * x), v / 2, D(".5"), shift) / 2
            assert (x > 0) == upper
        else:
            a, b = [D(d) / 2 for d in RATIOS[key]]
            p = beta(b / (a * x + b), b, a, shift) if upper else beta(a * x / (a * x + b), a, b, shift)
        assert 0 < p < 1
        return float(p.ln())


def grid():
    yield "Norm", "norm", {"location": 0, "scale": 1}, REF["invertNorm"]
    for k, v in STUDENTS.items():
        yield k, "t", {"df": v}, REF["betaT" if k == "T" else "invert" + k]
    for k, v in CHIS.items():
        yield k, "chisq", {"df": v}, REF["invert" + k]
    for k, (n, d) in RATIOS.items():
        yield k, "f", {"df1": n, "df2": d}, REF["beta" + k]


def inside():
    # For p<=2^-1022 all omitted relative corrections in the three
    # algebraic inverses are below 5p. The correction to a subnormal
    # result is less than half one unit in its final place.
    x = REF["tinyP"]
    yield "Norm", "norm", dict(location=0, scale=1), REF["tinyNormal"]
    yield "Student", "t", dict(df=2), [-1 / math.sqrt(2 * p) for p in x]
    yield "F", "f", dict(df1=2, df2=2), list(x)
    yield "Chi", "chisq", dict(df=2), [2 * p for p in x]


def wide():
    """Ten magnitudes for which the beta identity avoids a squared double."""
    with localcontext() as ctx:
        ctx.prec = 70
        for prob, cutoff in zip((1e-100, 1e-90), REF["cutoffHalf"], strict=True):
            df = D(".5")
            z = df / (df + D.from_float(cutoff) ** 2)
            assert abs((beta(z, df / 2, df, 64) / 2).ln() - D.from_float(prob).ln()) < D("1e-10")
        for twice in (1, 2, 4, 9, 32):
            df = D(twice) / 2
            a = df / 2
            half = D(".5")
            constant = log_gamma(a + half, 64) - log_gamma(a, 64) - (df * PI).ln() / 2
            for val, logp, logd in zip(
                REF["wideMagnitude"],
                REF["wideTail" + str(twice)],
                REF["wideDensity" + str(twice)],
                strict=True,
            ):
                x = D.from_float(val)
                lower = beta(df / (df + x * x), a, half, 64) / 2
                density = constant - (a + half) * (1 + x * x / df).ln()
                assert abs(logp - float(lower.ln())) < 1e-8, (twice, val, logp)
                assert abs(logd - float(density)) < 1e-8, (twice, val, logd)
    print("50 Student tails and 50 log densities verified beyond the finite-square boundary")


def check():
    wide()
    assert len(P) == 22 and sorted(set(P)) == P and min(P) == 2**-1000 and max(P) == 1 - 2**-53
    assert all(0 < p < 1 for p in P)
    assert REF["tinyP"] == [2.0**-n for n in (1074, 1050, 1023, 1022)]
    for p, q in zip(REF["tinyP"], REF["tinyNormal"], strict=True):
        # Two-sided Mills bounds from eight integrations by parts.
        z2 = q * q
        assert q < -37
        scale = term = 1.0
        for k in range(1, 9):
            term *= -(2 * k - 1) / z2
            scale += term
        assert abs(term) < 1e-16
        logp = math.log(scale) - (math.log(2 * math.pi * z2) + z2) / 2
        assert abs(logp - math.log(p)) < 1e-8
    for key in TINY_DF:
        for p, q in zip(REF["tinyP"], REF[key], strict=True):
            assert q < 0 and abs(log_tail(key, q, False) - math.log(p)) < 1e-8
    print("Sixteen Student cutoffs confirmed independently at the binary64 tail boundary")
    print("Four normal cutoffs independently checked at or below the smallest normal probability")
    count = 0
    for key, _, _, answers in grid():
        for p, cut in zip(P, answers, strict=True):
            want = math.log(min(p, 1 - p))
            result = log_tail(key, cut, p > 0.5)
            assert abs(want - result) <= 1e-8, (key, p, cut, want, result)
            assert abs(result - log_tail(key, cut, p > 0.5, 96)) <= 1e-12
            count += 1
    print(count, "R cutoffs verified by integrating each tail at the returned value")
    ordinary = [
        p
        for p, q in zip(P, REF["invertT"], strict=True)
        if abs(log_tail("T", q, p > 0.5) - math.log(min(p, 1 - p))) > 1e-8
    ]
    assert ordinary == P[:2]
    print("df 4.5 direct qt exceeds the reference check at", ordinary)
    for k in RATIOS:
        unreliable = []
        for p, q in zip(P, REF["invert" + k], strict=True):
            if not q or abs(log_tail(k, q, p > 0.5) - math.log(min(p, 1 - p))) > 1e-6:
                unreliable.append(p)
        print(k, "direct qf round-trip misses", len(unreliable), "of", len(P))
        assert len(unreliable) == dict(F=10, Ratio=6, Reverse=12, Finite=6)[k]


if __name__ == "__main__":
    check()
