"""Independent checks on the precomputed small-probability references."""

# SPDX-License-Identifier: Apache-2.0
from decimal import Decimal as D
from decimal import localcontext
from math import comb
from pathlib import Path

# Separate from the 1e-6 log-probability tolerance for the service.
ORACLE_ERROR = D("1e-9")
PI = D("3.141592653589793238462643383279502884197169399375105820974944")


def normal(z2):
    # Two-sided standard normal probability. In the right tail, integration
    # by parts gives alternating upper and lower bounds on the Mills ratio.
    term = scale = D(1)
    for i in range(1, 81):
        term *= -(2 * i - 1) / z2
        scale += term
        if abs(term) < D("1e-40"):
            break
    else:
        raise ArithmeticError("No narrow bracket for the normal tail")
    return ((2 / PI).ln() - z2.ln() - z2) / 2 + scale.ln()


def fixed(a, b, c, d):
    # Integer weights over tables with the same row and column totals.
    total = comb(a + b + c + d, a + b)
    if a == d == 0 and b == c:
        # All interior weights exceed one.
        return 2, D(2).ln() - D(total).ln()

    def weight(x):
        return comb(a + c, x) * comb(b + d, a + b - x)

    weights = [weight(x) for x in range(max(0, a - d), min(a + b, a + c) + 1)]
    assert sum(weights) == total
    threshold = weight(a)
    include = [w for w in weights if w <= threshold]
    return len(include), D(sum(include)).ln() - D(total).ln()


def student(df, t2):
    # For even df, integrate the power series for (1-x)^(-1/2) from
    # zero to z against x^(df/2-1). All terms are positive. At z<1/4
    # all omitted terms sum to less than the last included term.
    assert df % 2 == 0
    z = df / (df + t2)
    assert 0 < z < D("0.25")
    a = df // 2
    series = D(1) / a
    factor = D(1)
    for k in range(1, 120):
        factor *= (2 * k - 1) * z / (2 * k)
        term = factor / (k + a)
        series += term
        if term < series * D("1e-45"):
            break
    else:
        raise ArithmeticError("Student series did not converge")
    inverse_beta = D(a * comb(2 * a, a)) / (4**a)
    return a * z.ln() + (series * inverse_beta).ln()


def subnormal(values):
    def check(key, statistic, df, logp):
        first, second, ref = values[key]
        assert abs(first - statistic) < D("1e-10") + D("1e-15") * abs(statistic) and abs(df - second) < D(
            "1e-10"
        ), key
        assert -744 < logp < -735 and abs(logp - ref) <= ORACLE_ERROR, key

    for key, v, t2 in [
        ("SmallMean", 22, D("334e12") ** 2 * 23),
        ("SmallTwo", 22, D("683e12") ** 2 * 11 / 2),
        ("SmallTrim", 22, D("837e12") ** 2 * 11 / 3),
        ("Mean", 1024, D("1.789") ** 2 * 1025),
        ("Two", 1022, D("3.585") ** 2 * 511 / 2),
        ("Trim", 1018, D("4.646") ** 2 * 509 * 510 / 1700),
        ("Slope", 1022, D("1.793") ** 2 * 1022),
        ("Correlation", 1022, D("1.793") ** 2 * 1022),
    ]:
        check("edge" + key, t2.sqrt(), v, student(v, t2))
    for key, v, f in [
        ("edgeF", 1533, D("1.560") ** 2 * 511),
        ("edgeWelchF", 1022, D("1.802") ** 2 * 511 * 1533 / 1534),
    ]:
        # F with two numerator degrees of freedom has a power-law tail.
        check(key, f, v, -D(v) / 2 * (1 + 2 * f / v).ln())
    z = D("1.2") * 1022 / 32
    check("edgeHC3", z, 0, normal(z * z))
    check("edgeTable", 1472, 1, normal(D(1472)))
    check("edgeK", 1478, 2, -739)
    print("Thirteen near-underflow R values match decimal series and analytic tails")


def separated(values):
    # Independent samples have the same size. Their variances 20/3
    # and 80/3 give variance of the difference 10/3. F equals t^2.
    for power in (18, 26, 32, 40):
        delta, f, eta, common, unequal = values["split" + str(power)]
        target = D(2**power + 3) ** 2 * 3 / 10
        assert delta == 2**power + 3 and abs(f / target - 1) < D("1e-15")
        assert abs(eta - target / (target + 18)) < D("1e-15")
        assert abs(student(18, target) - common) < ORACLE_ERROR
        assert common < unequal < 0
    print("Four widely separated groups match F identities and direct Student log tails")
    for power in (10, 15, 20, 24, 25, 26):
        r, t, logp, low, high = values["near" + str(power)]
        scale = D(2**power)
        expected = scale / (scale**2 + 1).sqrt()
        assert abs(expected - r) < D("3e-16") and low < r < high
        assert abs(t / (D(6).sqrt() * scale) - 1) < D("1e-15")
        assert abs(student(6, 6 * scale**2) - logp) < ORACLE_ERROR
    print("Six nearly affine pairs match direct Student log tails and correlation identities")


def verify():
    values = {
        k: list(map(D, t))
        for k, *t in (
            line.split() for line in Path(__file__).with_name("reference.tsv").read_text().splitlines()
        )
    }
    subnormal(values)
    separated(values)
    checked = set()

    def require(label, first, logp):
        count, ref = values[label]
        assert label not in checked
        assert abs(first - count) < D("1e-12") and abs(logp - ref) <= ORACLE_ERROR, label
        checked.add(label)

    for n in (300, 980, 1200):
        z2 = D(3 * n * n) / (2 * n + 1)
        require(f"rankU{n}", -z2.sqrt(), normal(z2))
    z2 = D(1599)
    require("rankUTied", -z2.sqrt(), normal(z2))
    for n in (500, 1950, 2048):
        z2 = D(3 * n * (n + 1)) / (4 * n + 2)
        require(f"rankSigned{n}", z2.sqrt(), normal(z2))
    a, b = D("500.5"), D("1500.5")
    z2 = 1000 * (a + b) ** 2 / (a * a + b * b)
    require("rankSignedTied", z2.sqrt(), normal(z2))
    for n in (250, 525, 600, 50000):
        require(f"fixed{n}", *fixed(0, n, n, 0))
    require("fixedInterior", *fixed(1, 599, 599, 1))
    require("fixedUnequal", *fixed(3, 930, 589, 11))
    assert len(checked) == 14
    print("Eight log normal tails and six exact integer sums agree with the R references")


if __name__ == "__main__":
    with localcontext() as ctx:
        ctx.prec = 64
        verify()
