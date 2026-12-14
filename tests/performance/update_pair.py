"""Verify a software update with the same A, B and C recipes."""

# SPDX-License-Identifier: Apache-2.0
import math
import os


def historical_methods(baseline, updated):
    """Choose the exact recipes issued on the prior installation."""
    policy = os.getenv("LC_PRIOR_METHODS")
    if policy is None:
        return baseline != updated
    if policy != "current" or baseline == updated:
        raise ValueError("Specify current only for a pair of distinct builds with the same methods")
    return False


def check_layers(replays, *, same_implementation=False, preparation_only=False):
    """Pin the changes expected between the two reviewed builds."""
    assert set(replays) == set("ABC")
    expected = [[], ["parser", "transform", "method"], ["parser", "method"]]
    assert type(same_implementation) is type(preparation_only) is bool
    assert not (same_implementation and preparation_only)
    if same_implementation:
        expected = [[], [], []]
    if preparation_only:
        expected = [[], ["transform"], []]
    for case, fields in zip("ABC", expected, strict=True):
        result = replays[case]
        seconds = result["seconds"]
        assert type(seconds) in (int, float) and 0 < seconds <= 1800 and math.isfinite(seconds)
        layers = fields + ["environment"]
        assert result == dict(
            changedImplementations=sorted(fields),
            differences=layers,
            first=layers[0],
            repeat="exact match",
            retained=27 - len(fields),
            seconds=seconds,
        )
        assert type(result["retained"]) is int
