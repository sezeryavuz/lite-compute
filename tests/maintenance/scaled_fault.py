"""Challenge continuous tails, cutoffs and convergence in an isolated process."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "workers"))
import normal_cutoff
import scaled
from common import Reject


def run():
    tiny = math.nextafter(0, 1)
    tests = []

    def request(target, output, fn, x):
        tests.append((target, output, fn, x))

    for wrong in (math.inf, math.nan, 0, -1, 0.125):
        request("normal_cutoff.special.ndtri", wrong, "ppf", 0.75)
    for wrong in (0.01, -0.01, 1e-16):
        request("normal_cutoff.special.ndtri", wrong, "ppf", 0.5)
    near = math.nextafter(0.5, 1)
    request("normal_cutoff.special.ndtri", 1e-16, "ppf", near)
    for wrong in (math.nan, math.inf, -1, 0, 0.4):
        request("normal_cutoff.special.log_ndtr", wrong, "ppf", 0.25)
    for wrong in (math.nan, math.inf, -1, 1.01, 0.125, 0):
        request("scaled.special.ndtr", wrong, "cdf", 1.0)
    for wrong in (math.nan, math.inf, -1, 0, -1e4):
        request("scaled.special.log_ndtr", wrong, "sf", 9.0)
        request("scaled.special.log_ndtr", wrong, "cdf", -42.0)
    for q, phi in [(D(".5"), D(1)), (D(0), D(1)), (D(".17"), D(0)), (D(".17"), D(1))]:
        request("normal_cutoff.tail", (q, phi), "ppf", 0.8413447460685429)

    accepted = []
    for method, value, fn, x in tests:
        with patch(method, return_value=value):
            try:
                scaled.normal(dict(input=x), fn, -1 if method.endswith(".tail") else 0, 1)
            except Reject as exc:
                assert exc.error["code"] == "NUMERICAL_FAILURE"
            else:
                accepted.append((method, str(value), fn, x))

    for p, loc, scale in [(near, 0, tiny), (0.99, sys.float_info.max, sys.float_info.max)]:
        try:
            normal_cutoff.cutoff(p, loc, scale)
        except Reject as exc:
            assert exc.error["code"] == "NUMERICAL_FAILURE"
        else:
            accepted.append(("range", p))
    print(
        len(tests), "faults and two unrepresentable quantiles,", len(accepted), "accepted", accepted[:3]
    )
    assert not accepted


if __name__ == "__main__":
    run()
