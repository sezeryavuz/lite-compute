"""Compare every 2 x 2 table of size 2 to 12 with distinct binary allocations."""

# SPDX-License-Identifier: Apache-2.0
import sys
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
from pathlib import Path


def allocations():
    # For the first row take the first r positions, then place every
    # possible set of event labels among all observations. This uses no
    # factorials, probability libraries or assumptions about the modes.
    for n in range(2, 13):
        for r in range(1, n):
            for events in range(1, n):
                counts = Counter(sum(i < r for i in subset) for subset in combinations(range(n), events))
                for a, target in counts.items():
                    b, c = r - a, events - a
                    numerator = sum(amount for amount in counts.values() if amount <= target)
                    yield ((a, b), (c, n - r - c)), Fraction(numerator, counts.total())


def main():
    cases = dict(allocations())
    assert len(cases) == 1507
    encoded = "".join(
        f"{a},{b},{c},{d}={p.numerator}/{p.denominator}\n" for ((a, b), (c, d)), p in cases.items()
    )
    assert (
        sha256(encoded.encode("ascii")).hexdigest()
        == "9104164553b5c755bf7a337672386f5ae31c28b60698da586469d4d80e87de14"
    )
    assert cases[((0, 1), (1, 0))] == 1
    assert cases[((3, 0), (0, 3))] == Fraction(1, 10)
    assert cases[((0, 3), (4, 0))] == Fraction(1, 35)

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
    import numpy as np
    from inference import fisher_probability

    for cells, p in cases.items():
        result = fisher_probability({}, np.asarray(cells))
        assert abs(result["p"] - float(p)) <= 1e-12 + 1e-10 * float(p), cells
    print(len(cases), "fixed-margin tables matched exhaustive event allocation")


if __name__ == "__main__":
    main()
