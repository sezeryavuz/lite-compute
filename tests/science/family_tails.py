"""Rational multiplicity adjustments for reviewed binary64 probabilities."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
from decimal import Decimal, localcontext
from fractions import Fraction as Q

cell = Q(1, 2**1074)
normal = 2**52 * cell


def targets(values):
    # Enumerate distinct levels without sorting the vector. Each distinct
    # probability has a first and a last possible rank in its tie block.
    values = list(map(Q, values))
    n = len(values)
    assert all(0 < x <= 1 and Q(float(x)) == x for x in values)
    assert 1 <= n <= 1000
    bh = {}
    holm = {}
    for y in set(values):
        bh[y] = n * y / sum(v <= y for v in values)
        holm[y] = y * sum(v >= y for v in values)
    return dict(
        raw=list(values),
        bh=[min(bh[y] for y in bh if y >= x) for x in values],
        holm=[min(Q(1), max(holm[y] for y in holm if y <= x)) for x in values],
    )


def logged(value):
    with localcontext() as ctx:
        ctx.prec = 90
        z = Decimal(value.numerator) / value.denominator
        return str(z.ln())


def encode(value):
    # Store the exact probability in multiples of one binary64 step
    # above zero, and store the natural logarithm before rounding.
    return dict(units=str(value / cell), log=logged(value))


def examples():
    groups = {
        "half": [cell, cell, 1],
        "late": [3 * cell, 1, 2 * cell, cell, 2 * cell],
        "all": [11 * cell] * 4,
        "third": [2 * cell, 2 * cell, 1, 2 * cell],
        "cross": [normal, normal - cell, cell, normal + cell, 1],
        "endpoint": [1],
        "scaled": [cell, 3 * cell, 4 * cell],
        "mixed": [n * cell for n in (150, 30, 30, 5, 1, 500)],
        "transition": [Q(math.nextafter(1e-8, 0.0)), Q(1e-8), Q(math.nextafter(1e-8, 1.0)), Q(1, 2)],
    }
    ref = {name: targets(q) for name, q in groups.items()}
    assert ref["half"]["bh"] == [3 * cell / 2, 3 * cell / 2, 1]
    assert ref["half"]["holm"] == [3 * cell, 3 * cell, 1]
    assert ref["third"]["bh"] == [8 * cell / 3, 8 * cell / 3, 1, 8 * cell / 3]
    assert ref["all"]["bh"] == [11 * cell] * 4
    assert ref["scaled"]["bh"] == [3 * cell, 4 * cell, 4 * cell]
    assert ref["mixed"]["bh"] == [n * cell for n in (180, 45, 45, 15, 6, 500)]
    for answer in ref.values():
        for key in ("bh", "holm"):
            assert all(v <= a <= 1 for v, a in zip(answer["raw"], answer[key], strict=True))
        assert targets(answer["raw"][::-1]) == {k: v[::-1] for k, v in answer.items()}
    return {
        name: {k: [encode(v) for v in seq] for k, seq in answer.items()} for name, answer in ref.items()
    }


if __name__ == "__main__":
    print(json.dumps(examples(), sort_keys=True, indent=2))
