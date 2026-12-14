"""Tiny displacement times large scale must retain magnitude and sign."""

# SPDX-License-Identifier: Apache-2.0
import json
import math

from client import lab
from domain import here
from quantiles import compute, probabilities


def run(c):
    scale = 2.0**900
    ref = json.loads((here / "normal_offsets.json").read_text())
    failed = []
    count = 0
    for item in ref:
        centre = item["centre"]
        targets = item["probabilities"]
        v = probabilities(c, targets)
        params = dict(location=str(-centre * scale), scale=str(scale))
        result = compute(c, v, "norm", params)
        for row, p, delta in zip(result, targets, item["offsets"], strict=True):
            assert float(row["input"]) == p
            value = row["value"]
            expected = delta * scale
            count += 1
            if (
                not value
                or not math.isfinite(value)
                or abs(value - expected) > 1e-12 + 1e-10 * abs(expected)
                or abs(value / expected - 1) >= 1e-10
            ):
                failed.append((centre, p, value, expected))
    print(count, "scaled normal quantiles,", len(failed), "disagreements", failed[:2], flush=True)
    assert not failed and count == 45
    v = probabilities(c, [0.5])
    for location in (0, 1, -scale):
        params = dict(location=str(location), scale=str(scale))
        (median,) = compute(c, v, "norm", params)
        assert median["value"] == location
    print("Three normal medians equal their locations")


if __name__ == "__main__":
    with lab() as client:
        run(client)
