"""Analytic limits for ordered samples. Independent of the application."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
from fractions import Fraction as Q
from itertools import combinations_with_replacement
from statistics import median

limits = {"small": (150000, 1000000), "laptop": (250000, 2000000), "large": (1000000, 8000000)}


def evenly_spaced(n):
    # 1..n. With n divisible by four, each half-integer deviation
    # 1/2, 3/2, ..., n/2 - 1/2 occurs on each side of the median.
    assert n % 4 == 0
    x = Q(n + 1, 2)
    width = Q(n - 1, 2)
    return dict(
        n=n,
        median=float(x),
        mad=n // 4,
        iqr=float(width),
        q1=float(x - width / 2),
        q3=float(x + width / 2),
        lowerFence=float(x - 2 * width),
        upperFence=float(x + 2 * width),
        outside=0,
        quantiles=[float(1 + Q((n - 1) * k, 8)) for k in (1, 3, 5, 7)],
    )


def cases():
    d = 2**52
    pool = (-d, -2, 0, d - 1, d, d + 1, d + 4)
    for length in range(1, 10):
        for seq in combinations_with_replacement(pool, length):
            centre = Q(median(list(map(Q, seq))))
            distances = [abs(i - centre) for i in seq]
            yield seq, centre, median(distances)


def edges():
    for power in (-1022, -500, -1, 0, 1, 52, 500, 1022):
        for sign in (1, -1):
            start = math.ldexp(float(sign), power)
            before = math.nextafter(start, -math.inf)
            after = math.nextafter(start, math.inf)
            for a, b in ((before, start), (start, after)):
                for part in range(5):
                    cut = Q(a) + (Q(b) - Q(a)) * part / 4
                    # No binary64 number lies strictly between a and b.
                    yield cut, a if part == 0 else b, b if part == 4 else a


def main():
    # Check the hand calculation against the middle two ordered values
    # and the direct median of the absolute residuals at smaller sizes.
    for k in range(1, 65):
        rows = range(1, 4 * k + 1)
        q = evenly_spaced(len(rows))
        mid = median(rows)
        assert mid == q["median"] and median([abs(x - mid) for x in rows]) == q["mad"]
        assert q["q1"] == k + 0.75 and q["q3"] == 3 * k + 0.25
        assert q["iqr"] == q["q3"] - q["q1"]
        assert q["lowerFence"] == q["q1"] - 1.5 * q["iqr"] and q["upperFence"] == q["q3"] + 1.5 * q["iqr"]
        assert q["lowerFence"] < 1 and q["upperFence"] > len(rows)
    assert sum(1 for _ in cases()) == math.comb(16, 7) - 1
    assert sum(1 for _ in edges()) == 160
    result = {}
    for name, (n, cells) in limits.items():
        # Eight equal-length requests bind the cell budget. For small
        # this uses 125000, below the single-vector maximum of 150000.
        assert cells % 8 == 0 and cells // 8 <= n
        result[name] = dict(single=evenly_spaced(n), multi=evenly_spaced(cells // 8), cells=cells)
    print(json.dumps(result, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
