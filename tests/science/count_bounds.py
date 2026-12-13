"""Prove the count bracketing invariants on separately enumerated distributions."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
import discrete
from common import Reject


def check_bounds():
    trials = 0
    for n in range(2, 33):
        for a in range(1, 8):
            mode = (n + 1) * a // 8
            # Direct integer weights. Compare scaled sums without reusing
            # the production ratios, recurrence or normalization algorithm.
            mass = [math.comb(n, k) * a**k * (8 - a) ** (n - k) for k in range(n + 1)]
            for direction in (-1, 1):
                exact = sum(mass[:mode] if direction < 0 else mass[mode + 1 :])
                for scale in (1, 17, 2**64):
                    lower, error = discrete.walk(n, a, 8, mode, scale, direction)
                    weight = Fraction(scale * exact, mass[mode])
                    assert lower <= weight <= lower + error
                    trials += 1
    print(trials, "direct integer sums enclosed, including ties and truncated walks")


def refused(fn):
    try:
        fn()
    except Reject as e:
        assert e.error["code"] == "NUMERICAL_FAILURE"
        return
    raise AssertionError("unverified integer cutoff returned")


def check_stops():
    # First inverse exactly at a discontinuity. Force the interval algorithm
    # with little precision. It cannot prove equality and must abstain.
    try:
        discrete.bounded(8, 1, 2, [0.5**8], 32)
    except discrete.Uncertain:
        pass
    else:
        raise AssertionError("Unresolved left endpoint returned")
    assert discrete.quantiles("binom", [8, 0.5], [0.5**8]) == [0]
    with patch.object(discrete, "MAX_STEPS", 1):
        refused(lambda: discrete.quantiles("pois", [100], [0.85]))
    with patch.object(discrete, "bounded", side_effect=discrete.Uncertain) as attempted:
        refused(lambda: discrete.quantiles("pois", [1], [0.85]))
        assert attempted.call_count == 2
    # Check independence of order, duplicates and signed neighbour choices.
    p = [math.nextafter(0.5, 1), 0.5, math.nextafter(0.5, 0), 0.5]
    assert discrete.quantiles("binom", [999999999, 0.5], p) == [
        500000000,
        499999999,
        499999999,
        499999999,
    ]
    assert discrete.quantiles("pois", [0.5], [math.nextafter(0, 1), math.nextafter(1, 0)]) == [0, 14]
    print("Exact boundary, uncertainty, termination, order and duplicate checks passed")


if __name__ == "__main__":
    check_bounds()
    check_stops()
