# SPDX-License-Identifier: Apache-2.0
"""Use an explicit centered second pass in rational arithmetic as oracle."""

import math
import random
import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
from common import Reject
from reductions import Moments, exact_dot


def reference(values):
    fractions = list(map(Fraction, values))
    n = len(values)
    mean = sum(fractions) / n
    centered = sum((x - mean) ** 2 for x in fractions)
    return float(sum(fractions)), float(mean), float(centered / (n - 1)), float(centered / n)


def run():
    generator = random.Random(328)
    count = 0
    for scale in [-450, -200, -10, 0, 30, 230, 450]:
        for _ in range(40):
            a = [math.ldexp(generator.uniform(-1, 1), scale) for _ in range(20)]
            tiny = [v * 2**-67 for v in a[:7]]
            shifted = [a[0] + abs(a[0]) * x * 2**-50 for x in range(20)]
            for case in [a, a + tiny + [-x for x in a], shifted]:
                expected = reference(case)
                for sequence in [case, list(reversed(case))]:
                    b = list(reversed(sequence))
                    # Divide the magnitudes into separate signed terms. Python
                    # fractions multiply exactly before reducing the inner product.
                    target = sum(Fraction(x) * Fraction(y) for x, y in zip(sequence, b, strict=True))
                    assert exact_dot(sequence, b) == float(target)
                    stats = Moments()
                    for value in sequence:
                        stats.add(value)
                    found = (
                        stats.get("sum"),
                        stats.get("mean"),
                        stats.get("variance"),
                        stats.get("variance", 0),
                    )
                    assert found == expected
                    assert stats.get("sd") == math.sqrt(expected[2])
                    count += 1
    for x, y, metric in [(1e308, 1e308, "sum"), (1e308, -1e308, "variance"), (1e-300, 0, "variance")]:
        state = Moments()
        state.add(x)
        state.add(y)
        try:
            state.get(metric)
        except Reject as exc:
            assert exc.error["code"] == "NUMERICAL_FAILURE"
        else:
            raise AssertionError("Unrepresentable reduction")
    assert exact_dot([1e300, 1e300, 1], [1e300, -1e300, 1]) == 1
    for value in (1e-300, 1e300):
        try:
            exact_dot([value], [value])
        except Reject as exc:
            assert exc.error["code"] == "NUMERICAL_FAILURE"
        else:
            raise AssertionError("Unrepresentable dot product")
    print(count, "ordered reductions agree with centered fractions. Overflow and underflow refused.")


if __name__ == "__main__":
    run()
