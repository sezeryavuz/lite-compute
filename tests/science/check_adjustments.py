"""Exhaust all short families at and just above the two lower binary64 limits."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
from fractions import Fraction as Q
from itertools import combinations_with_replacement
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "workers"), str(root / "tests/science")]
from family_tails import cell, normal, targets
from inference import adjusted_tails


def check():
    choices = [cell, 2 * cell, 3 * cell, normal / 2, normal - cell, normal, normal + cell, Q(1)]
    families = count = 0
    for n in range(1, 8):
        for sample in combinations_with_replacement(choices, n):
            # Rank by exact common levels without any sort.
            ref = targets(sample)["bh"]
            # Both orders include repeated inputs and the boundary between
            # a decimal result and a result requiring its natural logarithm.
            for order in (range(n), range(n - 1, -1, -1)):
                values = np.array([float(sample[i]) for i in order])
                values.flags.writeable = False
                got = adjusted_tails(values)
                required = {i: ref[k] for i, k in enumerate(order) if ref[k] < normal}
                assert got.keys() == required.keys()
                for idx, q in required.items():
                    # Preserve the rational multiple of the smallest step
                    # before adding its binary exponent to the logarithm.
                    expected = math.log(float(q / cell)) - 1074 * math.log(2)
                    assert abs(got[idx] - expected) <= 1e-6
                families += 1
                count += n
    assert families == 2 * (math.comb(15, 8) - 1)
    assert count == 2 * 8 * math.comb(15, 9)
    print(families, "ordered families,", count, "adjustments, including ties, normal range and endpoints")


if __name__ == "__main__":
    check()
