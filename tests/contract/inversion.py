"""Verify continuous cutoffs, small tails and the smallest input probabilities."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys

from client import lab
from domain import here, method_id
from quantiles import compute, probabilities

sys.path.insert(0, str(here))
from continuous import REF, P, grid, inside, log_tail


def verify_inverses(c):
    failures = []
    for extreme, cases, targets in [(False, grid(), P), (True, inside(), REF["tinyP"])]:
        v = probabilities(c, targets)
        for key, family, params, expected in cases:
            misses = []
            try:
                rows = compute(c, v, family, params)
            except AssertionError as err:
                print(key, "request failed", str(err)[:120], flush=True)
                failures.append((key, "request"))
                continue
            previous = -math.inf
            for p, row, q in zip(targets, rows, expected, strict=True):
                assert row["input"] == p
                got = row["value"]
                valid = got is not None and math.isfinite(got) and abs(got - q) <= 1e-12 + 1e-10 * abs(q)
                if valid:
                    valid = got > previous
                    previous = got
                if valid and extreme and family in ("f", "chisq"):
                    valid = got == q
                if valid and not extreme:
                    try:
                        delta = log_tail(key, got, p > 0.5) - math.log(min(p, 1 - p))
                        valid = abs(delta) <= 1e-6
                    except (ArithmeticError, ValueError, AssertionError):
                        valid = False
                if not valid:
                    misses.append((p, got, q))
            print(key, len(misses), "inverse mismatches in", len(targets), misses[:1], flush=True)
            if misses:
                failures.append((key, len(misses)))
    return failures


def verify_probabilities(c):
    failures = []
    for key, family, params, cutoffs in grid():
        bad = []
        for upper in [False, True]:
            selected = [(p, q) for p, q in zip(P, cutoffs, strict=True) if (p > 0.5) == upper]
            v = probabilities(c, [q for _, q in selected])
            r = dict(
                method=method_id("distribution"),
                floatReview=True,
                response="target",
                distribution=family,
                operation="survival" if upper else "cdf",
                parameters=params,
            )
            try:
                rows = c.fit(v, r)["result"]["diagnostics"]
            except AssertionError as err:
                print(key, "forward request failed", str(err)[:120], flush=True)
                failures.append((key, "forward request"))
                continue
            for (p, q), row in zip(selected, rows, strict=True):
                # A JSON number can use integer syntax even when a field
                # is binary64. Compare the two binary64 encodings exactly.
                assert float(row["input"]).hex() == q.hex()
                value = row["value"]
                want = min(p, 1 - p)
                if (
                    not value
                    or abs(value - want) > 1e-12 + 1e-10 * want
                    or (
                        want < 1e-8
                        and (
                            abs(math.log(value) - math.log(want)) > 1e-6
                            or abs(row.get("logValue", math.inf) - math.log(want)) > 1e-6
                        )
                    )
                ):
                    bad.append((q, value, want))
        print(key, len(bad), "tail mismatches in", len(cutoffs), bad[:1], flush=True)
        if bad:
            failures.append((key, len(bad)))
    return failures


if __name__ == "__main__":
    with lab() as c:
        inverse = verify_inverses(c)
        tails = verify_probabilities(c)
        assert not inverse and not tails, (inverse, tails)
        print("236 continuous cutoffs and 220 independently checked cumulative or survival values passed")
