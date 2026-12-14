"""Exact expectations for finding unusual observations beyond the first page."""

# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction as Q

motion = (
    # First maximum absolute residual, signed residual, multiplicity, maximum leverage.
    (1, "0/1", 5, "3/5"),
    (4, "-2/5", 2, "3/5"),
)


def grouped_pairs():
    # Two predictor levels have 33 measurements each. The second group
    # has 32 twos and a single 35. Its mean is 3. The first mean is zero.
    # Each row has leverage 1/33. Two extra records never enter the fit.
    csv = ["time,distance", "6,9"] + ["0,0", "1,2"] * 32 + ["0,0", "1,", "1,35"]
    residuals = [0, -1] * 32 + [0, 32]
    assert sum(residuals) == sum(residuals[1::2]) == 0
    expected = [(i + 2, str(y) + "/1") for i, y in enumerate(residuals)]
    expected[-1] = (68, "32/1")
    return ("\n".join(csv) + "\n").encode(), expected


def factorial_end():
    # Last response in the balanced 2 x 2 example increases by 8 mV.
    # X'X = n I, last x = (1, 1, 1). With projection H, the residual
    # update is 8(I-H)[:,n-1]. Initial SSE = n and last residual = 1.
    n = 120000
    leverage = Q(3, n)
    last = 1 + 8 * (1 - leverage)
    sse = n + 16 + 64 * (1 - leverage)
    # For every other record the change has magnitude <= 24/n.
    other = 1 + 8 * leverage

    def cook(r):
        return r**2 / (3 * (sse / (n - 3))) * leverage / (1 - leverage) ** 2

    assert last == Q(44999, 5000) and sse == Q(75049999, 625)
    assert leverage < Q(6, n) and cook(other) < Q(4, n) < cook(last)
    assert cook(last) == Q(2024910001, 3001924910001)
    return last, leverage, cook(last)


def intervals(n):
    # Start a new interval whenever ceil(position * k/n) changes.
    k = min(24, n)
    first = 1
    for position in range(1, n + 1):
        if (position * k - 1) // n != ((position + 1) * k - 1) // n:
            yield first, position
            first = position + 1


def run():
    raw, rows = grouped_pairs()
    assert len(raw.splitlines()) == 69 and len(rows) == 66
    assert rows[-1] == (68, "32/1")
    for n in (3, 5, 23, 24, 25, 66, 97, 50000, 120000, 125000, 500000):
        segments = list(intervals(n))
        assert len(segments) == min(24, n)
        for j, (a, b) in enumerate(segments):
            assert a == j * n // len(segments) + 1 and b == (j + 1) * n // len(segments)
    assert list(intervals(120000))[-1] == (115001, 120000)
    print("Two exact fits, 66 complete pairs, 11 block layouts and last record", factorial_end())


if __name__ == "__main__":
    run()
