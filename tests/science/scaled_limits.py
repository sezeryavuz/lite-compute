"""Independent checks of finite quantities at the binary64 endpoints."""

# SPDX-License-Identifier: Apache-2.0
import sys
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

here = Path(__file__).parent
sys.path.insert(0, str(here))
from continuous import PI, beta, gamma, log_gamma

ref = {
    row[0]: list(map(float, row[1:]))
    for line in (here / "limits.tsv").read_text().splitlines()
    if (row := line.split())
}
small = [2.0**n for n in (-1074, -1073, -1060, -1030, -1023, -1022, -1018, -1000, -700, -511, -255)]
large = [2.0**n for n in (255, 511, 700, 1000, 1018, 1022, 1023)] + [sys.float_info.max]
ratios = [(0.25, 2), (2, 0.25), (2, 2), (1, 1), (8, 4), (7.5, 13.5), (250, 512)]
chis = [0.25, 1, 2, 4.5, 16, 64]
size = 2.0**1023
normal = [-size, -size / 2, 0.0, size / 2, size]
inverse_df = [4, 16, 64, 256]


def gaussian(z):
    # Integrate the series for exp(-x^2/2) between zero and z.
    assert abs(z) < 3
    term = area = z
    for j in range(1, 200):
        term *= -z * z / (2 * j)
        area += term / (2 * j + 1)
        if abs(term) < D("1e-69"):
            return D(".5") + area / (2 * PI).sqrt()
    raise ArithmeticError("Gaussian series")


def check():
    assert len(ref) == 44 and ref["small"] == small and ref["large"] == large
    count = 0

    def compare(value, name, index, tol="1e-9"):
        nonlocal count
        target = D.from_float(ref[name][index])
        assert abs(value - target) < D(tol), (name, index, value, target)
        count += 1

    for i, (u, v) in enumerate(ratios, 1):
        a, b = D(u) / 2, D(v) / 2
        log_b = log_gamma(a, 80) + log_gamma(b, 80) - log_gamma(a + b, 80)
        for j, value in enumerate(small + large):
            x = D.from_float(value)
            z = a * x / (a * x + b)
            w = b / (a * x + b)
            if value < 1:
                compare(beta(z, a, b, 64).ln(), f"Fleft{i}", j)
            else:
                compare(beta(w, b, a, 64).ln(), f"Fright{i}", j - len(small))
            compare(a * z.ln() + b * w.ln() - x.ln() - log_b, f"Fpdf{i}", j)
    for df in chis:
        a = D(df) / 2
        key = int(4 * df)
        for j, value in enumerate(small):
            x = D.from_float(value)
            compare(gamma(x / 2, a, 64).ln(), f"Cleft{key}", j)
            density = (a - 1) * x.ln() - x / 2 - a * D(2).ln() - log_gamma(a, 80)
            compare(density, f"Cpdf{key}", j)
    for df in inverse_df:
        a = D(df) / 2
        for p, q in zip(small, ref[f"Fcut{df}"], strict=True):
            x = D.from_float(q)
            original = beta(a * x / (1 + a * x), a, D(1), 64)
            assert abs(original.ln() - D.from_float(p).ln()) < D("1e-10")
            count += 1
    for j, x in enumerate(normal):
        z = D.from_float(x) / D.from_float(size) - 1
        compare(gaussian(z), "normalCdf", j, "1e-14")
        compare(gaussian(-z), "normalSf", j, "1e-14")
        compare(-z * z / 2 - (2 * PI).ln() / 2 - D.from_float(size).ln(), "normalPdf", j)
    for p, q in zip(ref["normalP"], ref["normalCut"], strict=True):
        z = D.from_float(q) / D.from_float(size) - 1
        assert abs(gaussian(z) - D.from_float(p)) < D("1e-14")
        count += 1
    assert count == 463
    print(count, "R quantities checked with decimal integrals and densities")


if __name__ == "__main__":
    with localcontext() as ctx:
        ctx.prec = 90
        check()
