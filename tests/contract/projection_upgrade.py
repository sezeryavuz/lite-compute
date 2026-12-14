"""Compare complete application outputs before and after a worker I/O change."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
from pathlib import Path

from client import Client, service, sha
from domain import col, independent, source
from models import factorial, recipe, schema


def cases(c):
    raw = "".join(factorial()).encode()
    v = c.upload(c.dataset("Synthetic factorial"), raw, schema)
    # Both historical binaries in this specific I/O comparison used 1.0.3.
    yield v, dict(recipe, method="linear@1.0.3"), range(1, 120001), range(1, 120001)
    levels = ["α", "β"]
    data = [
        (f"unit-{i:04d}", levels[(i // 7) % 2], f"{i % 7}.2", "NA" if i % 13 == 0 else i % 11)
        for i in range(1, 1002)
    ]
    v = source(
        c,
        data,
        [
            col("id", "id"),
            col("g", "category", levels=levels, reference="α"),
            col("x", "decimal", scale=1, unit="s"),
            col("y", "int64", unit="m", nulls=["NA"]),
        ],
    )
    design = dict(
        method="hc3@1.0.3",
        design=independent,
        response="y",
        floatReview=True,
        predictors=["x", "g"],
        references={"g": "α"},
        squares=["x"],
        interactions=[["x", "g[β]"]],
        where=[dict(column="x", op="gt", value="0.2", unit="s")],
        missing="complete_cases",
    )
    selected = [i for i in range(1, 1002) if i % 7]
    yield v, design, selected, [i for i in selected if i % 13]


def observation(c, v, method, selected, used):
    r = c.fit(v, method)
    result = r["result"]
    hashes = result["hashes"]
    # The analysis implementation must change. No other layer may change.
    implementation = hashes.pop("method")
    expected = bytearray()
    total = result["counts"]["total"]
    for name, keys in [("selected", selected), ("used", used)]:
        bits = bytearray((total + 7) // 8)
        for i in keys:
            bits[(i - 1) // 8] |= 1 << ((i - 1) % 8)
        expected.extend(bits)
        assert hashes[name] == sha(b"".join(i.to_bytes(8, "big") for i in keys))
    assert r["membership"]["sha256"] == sha(expected)
    files, _ = c.export(r)
    detail = files["diagnostics.jsonl"]
    assert detail.count(b"\n") == len(used)
    assert sha(detail) == hashes["diagnostics"]
    return implementation, (
        json.dumps(result, sort_keys=True, allow_nan=False),
        files["source-01.csv"],
        files["recipe.json"],
        detail,
    )


def collect(executable, root):
    with service(root, profile="laptop", executable=executable) as (host, code, _):
        c = Client(host, code)
        return [observation(c, *row) for row in cases(c)]


if __name__ == "__main__":
    old, new = (Path(p).resolve(strict=True) for p in sys.argv[1:])
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-matrix-") as folder:
        earlier = collect(old, Path(folder) / "earlier")
        current = collect(new, Path(folder) / "current")
    for (a, before), (b, after) in zip(earlier, current, strict=True):
        assert a != b
        assert before == after
        print("Identical masks, values, recipes and diagnostic bytes", len(before[-1]), sha(before[-1]))
