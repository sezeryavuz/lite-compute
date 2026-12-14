"""Hand expectations for a comparison of two lines on their common predictor range."""

# SPDX-License-Identifier: Apache-2.0
from fractions import Fraction as Q


def exact(value):
    scaled = value * 10**6
    if scaled.denominator != 1:
        return str(value)
    n, tail = divmod(abs(int(scaled)), 10**6)
    return ("-" if value < 0 else "") + f"{n}.{tail:06d}".rstrip("0").rstrip(".")


def reference(case, step):
    assert 0 <= step <= 100
    t = Q(step, 100)
    if case == "shifted":
        # Three adjacent times, one microsecond apart. The central observation
        # moves by one metre so the constant change in fitted value is 1/3 m.
        x = 999999999 + 2 * t / 10**6
        y = 2 + 4 * t
        change = Q(1, 3)
    elif case == "intersection":
        # On the overlapping range [3,4], compare y=2x and y=2x+1.
        x = 3 + t
        y = 2 * x
        change = Q(1)
    else:
        x = 4 * t
        y = 2 * x + (273 if case == "kelvin" else 0)
        # The fifth observation has projection weight (x-1)/5, the
        # middle one has weight 1/5 everywhere.
        if case == "centre":
            change = Q(1, 5)
        else:
            assert case in ("motion", "reverse", "tiny", "kelvin")
            change = (x - 1) / (5000000 if case == "tiny" else 5)
        if case == "reverse":
            y += change
            change *= -1
    return [exact(v) for v in (x, y, y + change, change)]


if __name__ == "__main__":
    assert reference("motion", 100) == ["4", "8", "8.6", "0.6"]
    assert reference("motion", 0) == ["0", "0", "-0.2", "-0.2"]
    assert reference("motion", 25) == ["1", "2", "2", "0"]
    assert reference("tiny", 100) == ["4", "8", "40000003/5000000", "3/5000000"]
    assert reference("shifted", 1) == ["49999999950000001/50000000", "2.04", "178/75", "1/3"]
    for i in range(101):
        x, a, b, d = reference("motion", i)
        assert reference("reverse", i) == [x, b, a, exact(-Q(d))]
        assert reference("centre", i)[-1] == "0.2"
        assert reference("intersection", i)[-1] == "1"
        assert reference("kelvin", i)[-1] == d
    print("Exact changes for five measured pairs, shifted times, reverse order and overlap")
