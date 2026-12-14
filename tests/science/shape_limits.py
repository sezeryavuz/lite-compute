"""Independent decimal probabilities for positive but very small degrees of freedom.

Only arithmetic and series from the reference scripts. No worker imports.
The two recurrences differ in shift by a factor of two. Even the shorter
one uses at least 512 terms for the normalizer. The next omitted Stirling
term is below 2e-47 in absolute log units.
"""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
from decimal import Decimal as D
from decimal import localcontext
from pathlib import Path

here = Path(__file__).parent
sys.path.insert(0, str(here))
from continuous import beta, gamma

powers = (25, 38, 55, 67, 97)
others = (0.5, 1, 2, 7.125)
grid = (-1023, -512, -201, -200, -150, -96, -54, -30, -12, 0, 1, 7, 14)


def compare(v, w):
    assert abs(v - w) < D("1e-14") * abs(w), (v, w)


def integral(x, a, b):
    if b is None:
        values = [1 - gamma(x / 2, a, shift) for shift in (512, 1024)]
    else:
        z = a * x / (a * x + b)
        assert z < D(".30")
        values = [1 - beta(z, a, b, shift) for shift in (512, 1024)]
        # Closed forms for incomplete beta integrals from direct integration.
        if b == 1:
            compare(values[0], 1 - z**a)
        if b == 2:
            compare(values[0], 1 - z**a * (1 + a - a * z))
    compare(*values)
    assert 0 < values[1] < D(".01")
    return float(values[1])


def compute():
    out = {}
    with localcontext() as ctx:
        ctx.prec = 105
        for k in powers:
            a = D(2) ** -k
            for b in others:
                out[f"F{k}_{b}"] = [integral(D(2) ** e, a, D(b)) for e in grid + (k - 3,)]
            out[f"Chi{k}"] = [integral(D(2) ** e, a, None) for e in grid if e <= 1]
    return json.dumps(out, sort_keys=True, indent=2)


if __name__ == "__main__":
    print(compute())
