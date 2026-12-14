"""Exact vector and cell boundaries for group preparation and description."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path

from sample import Sample, allocated, usage

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "tests/contract"))
from client import Client, service
from domain import col, method_id, preview_error, source
from reductions import aggregate, group
from upgrade import again

raw = (root / "testdata/order-limits.json").read_bytes()
assert (
    hashlib.sha256(raw).hexdigest() == "3d3eff3a929e00e76d327576bc02ad4be430cb2c9f2ffbba406eeb1b51602f49"
)
references = json.loads(raw)
probs = [0.125, 0.375, 0.625, 0.875]


def vector(c, target):
    n = target["n"]
    columns = [col("g", "id"), col("x", "int64", unit="m")]
    dataset = source(c, (("a", k) for k in range(n + 1, 0, -1)), columns)
    preview_error(c, dataset, "describe", "VECTOR_LIMIT", response="x")
    c.transform(dataset, [group(aggregate("median"))], error="VECTOR_LIMIT")
    assert c.get("/datasets/" + dataset["dataset"] + "/versions")["items"] == [dataset]
    selected = dict(column="x", op="le", value=str(n), unit="m")
    req = dict(
        method=method_id("describe"), response="x", quantiles=probs, floatReview=True, where=[selected]
    )
    run = c.fit(dataset, req)
    result = run["result"]
    assert result["counts"] == dict(total=n + 1, selected=n, used=n)
    assert result["exclusions"]["outside"] == [1]
    stats = result["estimates"]["groups"]["all"]
    for key, x in target.items():
        assert stats[key] == x, key
    assert stats["min"] == 1 and stats["max"] == n
    assert len(result["diagnostics"]) == 40 and not any(p["outside"] for p in result["diagnostics"])
    fresh = again(c, run)
    assert fresh["verification"]["state"] == "exact match" and fresh["verification"]["cache"] is False
    assert fresh["result"]["hashes"] == result["hashes"]
    print(n, "values, exact replay, extra record blocked by both paths", flush=True)


def cells(c, target, budget):
    n = target["n"]
    ids = [f"v{i}" for i in range(8)]
    columns = [
        col("g", "id"),
        *[col(k, "int64", unit="m") for k in ids],
        col("last", "int64", unit="m", nulls=["NA"]),
    ]

    def data():
        for i in range(1, n + 1):
            yield ("a", *(i if j % 2 else n + 1 - i for j in range(8)), 1 if i == n else "NA")

    v = source(c, data(), columns, "Eight ordered columns")
    items = [
        dict(fn=fn, id="out" + str(i), column=ids[i])
        for i, fn in enumerate(["median", "iqr", "mad", "median"])
    ]
    items.extend(
        dict(fn="quantile", id=f"q{i}", column=ids[4 + i], probability=p) for i, p in enumerate(probs)
    )
    beyond = group(*items, dict(fn="median", id="extra", column="last"), missing="available_cases")
    c.transform(v, [beyond], error="VECTOR_LIMIT")
    assert c.get("/datasets/" + v["dataset"] + "/versions")["items"] == [v]
    w = c.transform(v, [group(*items)])
    (audit,) = w["table"]["quality"]["history"]
    assert audit["orderedCells"] == budget == n * 8 and audit["orderRule"] == "type7@2"
    answers = [target[x["fn"]] for x in items[:4]] + target["quantiles"]
    assert w["table"]["sample"] == [["a", *answers]]
    print(budget, "cells, eight exact values and one extra cell blocked", flush=True)


def trial(exe, profile):
    expected = references[profile]
    cpu = usage()[0]
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-arrays-") as tmp:
        folder = Path(tmp) / "lab"
        with service(folder, profile=profile, executable=exe) as (host, code, p):
            c = Client(host, code, timeout=650)
            with Sample(p.pid, folder) as samples:
                vector(c, expected["single"])
                elapsed = time.monotonic() - start
                cells(c, expected["multi"], expected["cells"])
                saved = allocated(folder)
                assert not saved.get("scratch") and not saved.get("staging")
    print(
        json.dumps(
            dict(
                profile=profile,
                seconds=time.monotonic() - start,
                vectorSeconds=elapsed,
                cpuSeconds=usage()[0] - cpu,
                peak=samples.peak,
                saved=saved["total"],
            ),
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    trial(sys.argv[1], sys.argv[2])
