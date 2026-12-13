"""Compare archived 1.0.0 rank and contingency results with a fresh calculation."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path

from client import Client, service
from comparisons import rows
from domain import col, independent, references, source
from review_record import review_record, review_screen


def original(c):
    req = dict(response="y", group="g", contrast=["A", "B"], design=independent, floatReview=True)
    ranks = rows(c, [("A" if i < 980 else "B", i) for i in range(1960)])
    pairs = source(
        c,
        [(i, "B", 0) for i in range(1950)] + [(i, "A", i + 1) for i in range(1950)],
        [col("id", "id"), col("g", "text"), col("y", "int64", unit="1")],
    )
    table = rows(c, [("A", 0)] * 525 + [("B", 1)] * 525)
    cases = [
        (ranks, "mann_whitney", "rankU980", req),
        (
            pairs,
            "signed_rank",
            "rankSigned1950",
            dict(req, design=dict(independent, kind="paired", visit="g"), precision=0, symmetry=True),
        ),
        (table, "fisher", "fixed525", dict(req, event="1", fixedMargins=True)),
    ]
    records = []
    for version, method, ref, spec in cases:
        run = c.fit(version, dict(spec, method=method + "@1.0.0"))
        records.append((version, method, ref, run, c.export(run)))
    return records


def inspect(root, old, new):
    with service(root, executable=old) as (host, code, _):
        records = original(Client(host, code))
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        for version, method, ref, saved, package in records:
            updated = review_record(c, version, saved, package, method + "@1.0.1")
            estimates = updated["result"]["estimates"]
            assert estimates["p"] is None and abs(estimates["logP"] - references[ref][1]) <= 1e-6


def screen(root, old, new):
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        table = rows(c, [("A", 0)] * 525 + [("B", 1)] * 525)
        spec = dict(
            method="fisher@1.0.0",
            response="y",
            group="g",
            contrast=["A", "B"],
            design=independent,
            event="1",
            fixedMargins=True,
        )
        c.fit(table, spec)
    review_screen(root, new, "fisher@1.0.0", "fisher@1.0.1", "could lose a tail", "log p = -723.4071")


if __name__ == "__main__":
    earlier, current = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert earlier != current
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-rare-") as tmp:
        inspect(Path(tmp) / "old", earlier, current)
        print(
            "Three archived results readable, old versions blocked, three corrected replays matched",
            flush=True,
        )
        screen(Path(tmp) / "browser", earlier, current)
        print("Historical Fisher warning and explicit replacement confirmed by keyboard")
