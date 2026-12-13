"""Withhold conditional estimates if the numerical result violates the margins."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
from pathlib import Path
from types import SimpleNamespace as Record
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
import inference
from common import Reject


def evaluate(values):
    groups = ["A", "B"]
    levels = ["yes", "no"]
    cases = [(g, y) for g in groups for y in levels]
    cells = dict(zip(cases, values, strict=True))
    analysis = Record(kind="fisher", r=dict(contrast=groups, event="yes"))
    return inference.categorical(analysis, cells, groups, levels, {})


def check():
    finite = [1, 9, 11, 3]
    low = [0, 600, 600, 0]
    high = [600, 0, 0, 600]
    failures = []
    for cells, estimate, lower, upper in [
        (finite, math.nan, 0.01, 0.05),
        (finite, 0.02, math.nan, 0.03),
        (finite, 0.02, 0.01, math.nan),
        (finite, 0.02, -0.01, 0.03),
        (finite, math.inf, 0, math.inf),
        (finite, 0.02, 0.01, math.inf),
        (finite, 0.02, 0.03, 0.04),
        (finite, 0.02, 0.01, 0.01),
        (finite, 0, 0, 0.02),
        (low, 0.01, 0.005, 0.02),
        (high, 0.01, 0.005, 0.02),
    ]:
        response = Record(
            statistic=estimate, confidence_interval=lambda **kw: Record(low=lower, high=upper)
        )
        with patch.object(inference, "odds_ratio", return_value=response):
            try:
                evaluate(cells)
            except Reject as e:
                assert e.error["code"] == "NUMERICAL_FAILURE"
            else:
                failures.append((cells, estimate, lower, upper))
    for failure in [RuntimeError("no root"), ValueError("invalid bracket")]:
        with patch.object(inference, "odds_ratio", side_effect=failure):
            try:
                evaluate(finite)
            except Reject as e:
                assert e.error["code"] == "NUMERICAL_FAILURE" and str(failure) not in str(e.error)
            else:
                raise AssertionError("Unresolved odds escaped")
    assert not failures, failures
    assert evaluate(low)["estimate"] == 0 and evaluate(high)["estimate"] == "infinite"
    print("Eleven invalid outputs and two odds solver errors refused, both boundaries retained")


if __name__ == "__main__":
    check()
