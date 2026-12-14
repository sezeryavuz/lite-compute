"""Reproduce two binary64 identities in historical synthetic CI output.

This is a consistency check on measurements. The R and analytic expectations
are separate and never use the resolved signs or the observed digests.
"""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import re
import subprocess
import sys
from copy import deepcopy
from decimal import Decimal
from itertools import product
from pathlib import Path

tests = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(tests / "performance"))
sys.path.insert(0, str(tests / "science"))
from estimate_digest import exported
from exchange_review import absolute, check_field, decision, layout, relative
from factorial_tails import compare_fit
from portability import stored


def candidates(x, distance, field):
    # The historical report retained the absolute difference, rounded
    # in binary64. Include adjacent floats that round to that distance.
    assert math.isfinite(distance) and distance > 0
    values = set()
    for point in (x - distance, x + distance):
        if field == "qrDifference" and point < 0:
            continue
        for direction in (math.inf, -math.inf):
            y = point
            while abs(x - y) == distance:
                assert math.isfinite(y) and len(values) < 128
                values.add(y)
                y = math.nextafter(y, direction)
    assert values
    return sorted(values)


def locate(estimates, keys):
    node = estimates
    for part in keys[1:-1]:
        node = node[int(part)] if isinstance(node, list) else node[part]
    key = int(keys[-1]) if isinstance(node, list) else keys[-1]
    return node, key


def recover(name, previous, digest, entries):
    assert exported(name, previous) != digest
    now = deepcopy(previous)
    slots, options = [], []
    for path, item in entries.items():
        keys = path.split("/")
        check_field(name, "estimates", keys)
        field = keys[-2] if keys[-1].isdigit() else keys[-1]
        parent, key = locate(now, keys)
        assert item["changed"] == 1
        options.append(candidates(parent[key], item["maxAbsolute"], field))
        slots.append((parent, key, parent[key], field))
    count = math.prod(map(len, options))
    assert 0 < count <= 100000
    result = None
    for row in product(*options):
        for (parent, key, _, _), value in zip(slots, row, strict=True):
            parent[key] = value
        if exported(name, now) == digest:
            assert result is None
            for (_, _, old, field), value in zip(slots, row, strict=True):
                assert decision(field, old, value)[0]
            result = deepcopy(now)
    assert result is not None
    print(name, digest[:7], "one matching assignment in", count)
    return result


def known_answers(name, result):
    if name == "C":
        compare_fit(result)
        assert result["r2"] == 13 / 14 and 0 <= result["qrDifference"] <= 1e-12
        assert result["orthogonality"] == 0
    else:
        assert name == "B"
        rows = (tests / "science/reference.tsv").read_text().splitlines()
        (target,) = [line.split()[1:] for line in rows if line.startswith("welch\t")]
        assert result["estimate"] == 2 and result["unit"] == "mg/L"
        values = [result[k] for k in ("statistic", "df", "se", "p")] + result["interval"]
        for value, expected in zip(values, map(Decimal, target), strict=True):
            assert abs(Decimal(value) - expected) <= absolute + relative * abs(expected)


def validate_report(name, record):
    rows, width, estimates = layout[name]
    for label, n in (("diagnostics", rows * width), ("estimates", estimates)):
        section = record[label]
        assert section["fields"] == n
        assert section["changed"] == sum(d["changed"] for d in section["differences"].values())
        assert 0 <= section["changed"] <= n
        assert (label in record["layers"]) == bool(section["changed"])
    # The jobs compared every row. Only counts and maxima are archived.
    # A maximum below the absolute tolerance suffices for these three fields.
    diag = record["diagnostics"]["differences"]
    for key, item in diag.items():
        assert key in {"normalQuantile", "leverage", "cook"}
        assert type(item["changed"]) is int and 0 < item["changed"] <= rows
        assert 0 < Decimal(item["maxAbsolute"]) <= absolute
    if name == "A":
        assert record["layers"] == []
    if name == "B":
        assert record["layers"] == ["core", "diagnostics", "estimates", "summary"]
        assert list(diag) == ["normalQuantile"] and diag["normalQuantile"]["changed"] == 2
    if name == "C":
        assert record["layers"] == ["core", "diagnostics", "estimates"]
        assert {k: d["changed"] for k, d in diag.items()} == dict(
            cook=120000, leverage=120000, normalQuantile=19405
        )


def verify():
    report = json.loads(Path("docs/evidence/deltas-6529b00.json").read_bytes())
    assert report["revision"].startswith("6529b00")
    assert report["merge"] != report["revision"]
    assert all(re.fullmatch("[0-9a-f]{40}", report[k]) for k in ("revision", "merge", "tree"))
    if subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"]).strip() == b"false":
        tree = subprocess.check_output(["git", "rev-parse", report["revision"] + "^{tree}"])
        assert report["tree"] == tree.decode().strip()
    runs, observed = report["runs"], report["observations"]
    assert len(runs) == len({r["run"] for r in runs}) == 3
    assert len({r[k] for r in runs for k in ["client", "container"]}) == 6
    for i, row in enumerate(runs):
        assert row["checkout"] == report["merge" if i else "revision"]
        for key in ("clientResults", "containerResults"):
            assert [observed[v]["name"] for v in row[key]] == list("ABC")
    for key in ("clientResults", "containerResults"):
        assert set(observed) == {digest for row in runs for digest in row[key]}
    results = {"B": [], "C": []}
    for core, record in observed.items():
        name = record["name"]
        validate_report(name, record)
        before = json.loads(stored(name)["result.json"])
        if name == "A":
            assert core == before["hashes"]["core"]
            continue
        estimates = recover(name, before["estimates"], core, record["estimates"]["differences"])
        known_answers(name, estimates)
        results[name].append(estimates)
    assert len(results["B"]) == 1
    first, second = results["C"]
    gaps = sorted(v.pop("qrDifference") for v in (first, second))
    assert gaps[0] < gaps[1] and first == second
    print("The only differing Factorial estimate is qrDifference", *gaps)


if __name__ == "__main__":
    verify()
