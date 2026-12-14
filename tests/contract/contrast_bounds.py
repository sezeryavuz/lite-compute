"""Signed values and ordered magnitudes need separate precision checks."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
from decimal import Decimal, localcontext
from pathlib import Path

from centres import CONTRAST, FIELDS, RESPONSE, M
from client import lab
from comparisons import rows
from domain import close, independent, method_id, source
from nearly_affine import REQUEST, series
from unit_scale import column, floating

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "science"))
from tiny import student


def study(c):
    def fit(v, k, args, code=None):
        return c.fit(v, dict(method=method_id(k), floatReview=True, **args), error=code)

    v = rows(c, [("B", x) for x in (2, 3, 4)])
    fit(v, "one", dict(RESPONSE, null="1000000000000000000", nullUnit="1"), "COLLAPSED_VALUES")
    paired = dict(CONTRAST, design=dict(independent, kind="paired", visit="g"))
    signed = dict(paired, precision=0, symmetry=True)

    def pair(first):
        return source(
            c, [(i, g, x if g == "B" else i) for i, x in enumerate(first) for g in "AB"], FIELDS
        )

    same = pair([M, M, M])
    fit(same, "paired", paired, "COLLAPSED_VALUES")
    fit(same, "signed_rank", signed, "COLLAPSED_VALUES")
    opposite = pair([M, -M, 3])
    fit(opposite, "signed_rank", signed, "COLLAPSED_VALUES")
    # The raw paired differences are M, −M−1 and 1.
    # Their exact real-valued sum is zero. The worker must not
    # manufacture a contrast by rounding away the one-unit residual.
    print("Same-sign collapse and collisions of ranked magnitudes denied", flush=True)
    with localcontext() as ctx:
        ctx.prec = 75
        expected_log = float(student(6, Decimal(6) * 2**60))
    for sign in (1, -1):
        result = fit(series(c, 30, sign), "pearson", REQUEST)["result"]
        p = result["estimates"]["pairs"][0]
        assert p["estimate"] == sign and p["roundedToBoundary"]
        assert "ROUNDED_CORRELATION" in result["warnings"]
        close(p["logP"], expected_log, 1e-6)
        close(p["statistic"], sign * math.sqrt(6) * 2**30)
        assert p["df"] == 6 and p["p"] > 0
    print("Finite test retained when a nonperfect coefficient rounds to either endpoint")
    # A float column has already been converted. The nearest short
    # decimal rendering of 2^56 ends in 40, the stored value ends in 36.
    floats = floating(c, [FIELDS[0], column("y")], list(enumerate([float(M), float(-M + 16), 0.0])))
    checks = [
        (floats, "one", dict(RESPONSE, null="1", nullUnit="1"), 13 / 3),
        (rows(c, [("B", x) for x in (M, 1, -M)]), "one", dict(RESPONSE, null="1", nullUnit="1"), -2 / 3),
        (opposite, "paired", paired, 0),
    ]
    errors = []
    for v, k, opts, mean in checks:
        e = fit(v, k, opts)["result"]["estimates"]
        try:
            close(e["estimate"], mean)
            close(e["se"], M / math.sqrt(3))
            close(e["statistic"] * M, mean * math.sqrt(3))
            close(e["p"], 1)
            assert e["df"] == 2
        except AssertionError as err:
            errors.append((k, str(err)))
    assert not errors, errors
    print("Subtracted units retained through one-sample and paired means")


if __name__ == "__main__":
    with lab() as client:
        study(client)
