# SPDX-License-Identifier: Apache-2.0
"""Standard library only. Re-derive the exact vectors without a running service."""

import csv
import hashlib
import io
import json
from fractions import Fraction
from itertools import product
from math import comb
from pathlib import Path

root = Path(__file__).resolve().parents[2]
expected = json.loads((root / "testdata/vectors.json").read_text())
recipe = json.loads((root / "testdata/motion.json").read_text())


def digest(data):
    if not isinstance(data, bytes):
        data = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def rational(x):
    return f"{x.numerator}/{x.denominator}"


def motion(i):
    raw = (root / "web/examples/motion.csv").read_bytes()
    if i:
        raw = raw.replace(b"4,8", b"4,9")
    rows = list(csv.reader(io.StringIO(raw.decode())))[1:]
    typed = [[str(int(v) * 10**6) if v else None for v in row] for row in rows]
    choices = [j for j, row in enumerate(rows, 1) if 0 <= int(row[0]) <= 5]
    ids = [j for j in choices if all(rows[j - 1])]
    x, y = zip(*[map(int, rows[j - 1]) for j in ids])
    # Eliminate the intercept from the two normal equations.
    b = Fraction(sum((t - 2) * d for t, d in zip(x, y)), 10)
    a = Fraction(sum(y), 5) - 2 * b
    residuals = [d - a - t * b for t, d in zip(x, y)]
    assert sum(residuals) == sum(t * r for t, r in zip(x, residuals)) == 0
    sse = sum(r * r for r in residuals)
    r2 = 1 - sse / sum((d - Fraction(sum(y), 5)) ** 2 for d in y)
    core = dict(n=5, slope=rational(b), intercept=rational(a), sse=rational(sse), r2=rational(r2))
    for key, value in dict(raw=raw, typed=typed, core=core).items():
        assert digest(value) == expected[key][i], key
    for key, value in dict(selected=choices, used=ids, recipe=recipe).items():
        assert digest(value) == expected[key], key
    assert list(map(rational, residuals)) == expected["residuals"][i]
    return raw, core


def factorial(n=120000, delta=0, scale=1, width=4):
    triples = list(product((-1, 1), repeat=3))
    yield "sample,x,z,y" + "".join(",pad%d" % k for k in range(4, width)) + "\n"
    for i in range(n):
        x, z, e = triples[i % 8]
        y = (10 + 2 * x - 3 * z + e + (delta if i + 1 == n else 0)) * scale
        yield f"{i + 1},{x},{z},{y}" + ",1" * (width - 4) + "\n"


if __name__ == "__main__":
    for i in (0, 1):
        print(motion(i)[1])
    weights = [comb(12, k) * comb(12, 10 - k) for k in range(11)]
    p = Fraction(sum(w for w in weights if w <= weights[1]), comb(24, 10))
    assert p == Fraction(41, 14858)
    print("Fisher", p, "factorial", digest("".join(factorial()).encode()))
