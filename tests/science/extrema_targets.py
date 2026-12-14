"""Frozen controls for a second check of the finite-range reference, outside the worker."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import math
import sys
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from itertools import combinations
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
from range_grid import groups, union_bounds

# Neither quadrature may be selected on the basis of agreement.
orders = ((128, 24), (256, 48))
target = here / "range-adaptive.tsv"


def close(value, expected, probability=False):
    assert math.isfinite(value)
    x, y = Decimal(value), Decimal(expected)
    limit = Decimal("1e-12") + Decimal("1e-10") * abs(y)
    if probability:
        assert 0 < x <= 1 and 0 < y <= 1
        if y < Decimal("1e-8"):
            assert abs(x.ln() - y.ln()) <= Decimal("1e-6"), (value, expected)
            return
    assert abs(x - y) <= limit, (value, expected)


@dataclass(frozen=True)
class Check:
    label: str
    k: int
    df: float
    q: float
    tail: Decimal
    cutoff: Decimal | None = None
    effect: Fraction | None = None
    scale: float | None = None
    endpoints: tuple | None = None

    def validate(self, observed, critical):
        close(observed, self.tail, True)
        assert 0 < critical < 16
        if self.q == 0:
            assert self.tail == observed == 1
        if self.label in ("point17", "point18"):
            lo, hi = union_bounds(self.k, int(self.df), int(self.q))
            assert lo < Fraction(observed) < hi
        if self.cutoff is not None:
            close(critical, self.cutoff)
        else:
            half = self.scale * critical
            close(float(self.effect) - half, self.endpoints[0])
            close(float(self.effect) + half, self.endpoints[1])
        assert (observed < 0.05) == (self.q > critical)


def targets():
    raw = target.read_bytes()
    assert (
        hashlib.sha256(raw).hexdigest()
        == "708d36d10eaab118ce5743f78741bf9f53654c6af6860975e6c08c338d8e5eb0"
    )
    rows = {}
    for line in raw.decode("ascii").splitlines():
        label, *fields = line.split("\t")
        assert label not in rows and len(fields) == 5
        rows[label] = tuple(map(Decimal, fields))
    assert len(rows) == 42
    for i in range(1, 19):
        label = f"point{i}"
        k, df, q, p, cutoff = rows.pop(label)
        assert k == int(k)
        yield Check(label, int(k), float(df), float(q), p, cutoff)
    for name, values in groups.items():
        k = len(values)
        n = [len(v) for v in values]
        means = [Fraction(sum(v), len(v)) for v in values]
        sums = [sum((x - m) ** 2 for x in v) for m, v in zip(means, values, strict=True)]
        pooled_df = sum(n) - k
        for i, j in combinations(range(k), 2):
            effect = means[j] - means[i]
            for kind in ("pooled", "welch"):
                label = f"{name}.{kind}{j + 1}-{i + 1}"
                difference, nu, lo, hi, p = rows.pop(label)
                close(float(effect), difference)
                if kind == "pooled":
                    df = pooled_df
                    se2 = (1 / Fraction(n[i]) + 1 / Fraction(n[j])) * sum(sums) / df
                else:
                    a, b = (sums[t] / (n[t] * (n[t] - 1)) for t in (i, j))
                    se2 = a + b
                    df = se2**2 / (a**2 / (n[i] - 1) + b**2 / (n[j] - 1))
                close(float(df), nu)
                scale = math.sqrt(float(se2 / 2))
                q = abs(float(effect)) / scale
                yield Check(label, k, float(df), q, p, None, effect, scale, (lo, hi))
    assert not rows


if __name__ == "__main__":
    cases = list(targets())
    assert len(cases) == 42 and sum(c.q == 0 for c in cases) == 4
    assert sum(c.cutoff is not None for c in cases) == 18
    for x, y, p in [
        (0.0, 1e-15, True),
        (1e-14, 1e-15, True),
        (0.0, 1e-10, False),
        (1.0000001, 1.0, True),
    ]:
        try:
            close(x, y, p)
        except AssertionError:
            continue
        raise AssertionError("false agreement")
    print("18 finite settings, 24 directed contrasts, four null effects and four comparison refusals")
