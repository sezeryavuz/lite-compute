"""Retain older F cutoffs and permit an explicitly reviewed recalculation."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path

from client import Client, service
from quantiles import probabilities
from review_record import review_record, review_screen
from tiny_f import expected, targets

OLD = "distribution@1.0.3"
NEW = "distribution@1.0.5"


def save(c):
    version = probabilities(c, targets[:2])
    recipe = dict(
        method=OLD,
        response="target",
        floatReview=True,
        distribution="f",
        operation="quantile",
        parameters=dict(df1=1, df2=2),
    )
    historical = c.fit(version, recipe)
    a, b = historical["result"]["estimates"]["values"]
    assert a == b and a > expected[1]
    return version, historical, c.export(historical)


def check(root, older, candidate):
    with service(root, executable=older) as (host, code, _):
        items = save(Client(host, code))
    with service(root, False, executable=candidate) as (host, code, _):
        updated = review_record(Client(host, code), *items, NEW)
        assert updated["result"]["estimates"]["values"] == expected[:2]
    print("Two rounded F cutoffs preserved, distinct exact targets and fresh replay verified")


if __name__ == "__main__":
    old, new = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-review-limits-") as temp:
        base = Path(temp)
        check(base / "api", old, new)
        with service(base / "ui", executable=old) as (host, code, _):
            save(Client(host, code))
        review_screen(
            base / "ui",
            new,
            OLD,
            NEW,
            "Extreme F and chi-square",
            "Showing 2 of 2",
            design=False,
            cells=("1e-323", "1.61895e-319"),
        )
        print("Keyboard review showed both cutoffs at 320 pixels")
