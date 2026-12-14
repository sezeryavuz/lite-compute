"""Compare historical and current synthetic results against each other and independent references."""

# SPDX-License-Identifier: Apache-2.0
import io
import json
import math
import re
import struct
from itertools import accumulate, chain
from pathlib import Path

from exchange_details import Layer, digest, reference
from exchange_review import layout

root = Path(__file__).resolve().parents[2] / "testdata/replay-8463f08"
# These pin observations from the Apple silicon run. The scientific
# expectations are in reference(), independently of these file digests.
results = {
    "A": "a2f8bd946acb1900e075513545fb7f26b329ac9ef3cbbc6cca62730d63cd29f2",
    "B": "585147233aabdd3b7e7debbaf27cad647395347acb2cc179fbb38f25ee52c8b9",
    "C": "09a60191682a8d75c67ebfa6975b251b83af95d660c3f29ec0fa47485cd614f3",
}
detail = "diagnostics.jsonl"


def rebuild(scores, cells):
    # Store successive differences of the unsigned binary64 bit patterns.
    # The two interleaved ranks each have their own zero initial conditions.
    assert len(scores) == 120000 and len(cells) == 3 + 8
    low, high = scores[::2], scores[1::2]
    for _ in range(4):
        low, high = accumulate(low), accumulate(high)
    out = io.BytesIO()
    for i, bits in enumerate(chain.from_iterable(zip(low, high, strict=True))):
        quantile = struct.unpack(">d", bits.to_bytes(8, "big"))[0]
        # The first three rows precede the repeating eight-cell pattern.
        cell = cells[i if i < 3 else 3 + (i - 3) % 8]
        row = dict(cell, record=i + 1, normalQuantile=quantile)
        out.write(json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode())
        out.write(b"\n")
    return out.getvalue()


def stored(name):
    original = (root / (name + ".json")).read_bytes()
    assert digest(original) == results[name]
    parts = {"result.json": original}
    if name == "B":
        parts[detail] = (root / "assay.jsonl").read_bytes()
    if name == "C":
        scores = [int(i) for i in (root / "scores.txt").read_bytes().split()]
        cells = json.loads((root / "cells.json").read_bytes())
        parts[detail] = rebuild(scores, cells)
    return parts


class Differences(Layer):
    def __init__(self):
        super().__init__()
        self.metrics = {}

    def walk(self, x, y, path, field=""):
        if not isinstance(x, (dict, list)) and x != y:
            assert type(x) in (int, float) and type(y) in (int, float)
            # Paths for estimates distinguish terms. Rows in the stream
            # share the same shape, so group those changes by column.
            label = field if path.startswith("rows/") else path
            entry = self.metrics.setdefault(label, {"changed": 0, "maxAbsolute": 0.0})
            entry["changed"] += 1
            entry["maxAbsolute"] = max(entry["maxAbsolute"], abs(x - y))
            assert math.isfinite(entry["maxAbsolute"])
        super().walk(x, y, path, field)

    def review(self, n):
        assert self.fields == n and self.failed == 0, self.failed
        assert sum(metric["changed"] for metric in self.metrics.values()) == self.changed
        return dict(fields=self.fields, changed=self.changed, differences=self.metrics)


def audit(name, past, current):
    # Both the observations and today's results must pass the analytic,
    # R and exact-vector checks before comparing floating-point values.
    a, b = [reference(name, x) for x in (past, current)]
    assert a["warnings"] == b["warnings"]
    h, g = a["hashes"], b["hashes"]
    assert h.keys() == g.keys()
    assert all(re.fullmatch("[0-9a-f]{64}", value) for value in g.values())
    assert digest(current["source-01.csv"]) == h["raw"]
    changed = {k for k in h if h[k] != g[k]}
    assert changed <= (set() if name == "A" else {"core", "summary", "estimates", "diagnostics"})
    estimates = Differences()
    estimates.walk(a["estimates"], b["estimates"], "estimates")
    rows = Differences()
    streams = [io.BytesIO(x.get(detail, b"")) for x in (past, current)]
    for i, (x, y) in enumerate(zip(*streams, strict=True)):
        rows.walk(json.loads(x), json.loads(y), "rows/" + str(i))
    assert bool(rows.changed) == ("diagnostics" in changed)
    assert bool(estimates.changed) == ("estimates" in changed) == ("core" in changed)
    assert "summary" not in changed or estimates.changed
    n, width, fields = layout[name]
    return dict(
        core=g["core"],
        layers=sorted(changed),
        estimates=estimates.review(fields),
        diagnostics=rows.review(n * width),
    )
