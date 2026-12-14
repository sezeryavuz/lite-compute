"""Inspect both transfers outside the service and reject a last-record change."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
from client import lab
from exchange import generate, inspect
from exchange_details import Layer, digest, reference
from exchange_review import check_details
from portability import Differences, audit, configuration, observed_bits, stored


def check_observations():
    target = {
        "os": "linux",
        "arch": "amd64",
        "other": "synthetic-canary",
        "runtime": {
            "blas": "OpenBLAS",
            "lapack": "OpenBLAS",
            "threadLimits": dict(blas=1, duckdb=1, omp=1),
            "cpu": dict(avx2=True, avx512f=False, fma=True, asimd=False, sve=False),
        },
    }
    assert configuration(target) == dict(target="linux-amd64", blas="OpenBLAS", enabled=["avx2", "fma"])
    for pair in ([], ["Haswell", "Haswell"], ["SkylakeX", "Zen"]):
        assert configuration(dict(target, blasTargets=pair)) == dict(
            configuration(target), blasTargets=pair
        )
    for bad in (
        None,
        "Haswell",
        ["synthetic-canary"] * 2,
        ["Haswell"],
        ["Zen"] * 3,
        ["Haswell", "ARMV8"],
        ["CortexA72"] * 2,
        [False, "Haswell"],
    ):
        try:
            configuration(dict(target, blasTargets=bad))
        except AssertionError:
            continue
        raise AssertionError("Invalid library observations")
    path = "estimates/coefficients/1/interval/0"
    data = dict(coefficients=[{}, dict(interval=[-0.0, 2.0])])
    assert observed_bits("C", data, [path]) == {path: "8000000000000000"}
    assert observed_bits("B", dict(p=0.5), ["estimates/p"]) == {"estimates/p": "3fe0000000000000"}
    for field, replacement in (
        ("cpu", dict(target["runtime"]["cpu"], extra=True)),
        ("cpu", dict(target["runtime"]["cpu"], avx2=1)),
        ("blas", "synthetic-canary"),
        ("threadLimits", dict(blas=4, duckdb=1, omp=1)),
    ):
        try:
            configuration(dict(target, runtime=dict(target["runtime"], **{field: replacement})))
        except AssertionError:
            continue
        raise AssertionError("Invalid configuration")
    for name, field, value in (
        ("B", "other", 2),
        ("A", "p", 0.5),
        ("B", "p", True),
        ("C", "r2", float("inf")),
    ):
        try:
            observed_bits(name, {field: value}, ["estimates/" + field])
        except AssertionError:
            continue
        raise AssertionError("Invalid synthetic observation")


def check_portability():
    check_observations()
    # Exercise the comparison branch even on identical builds.
    metrics = Differences()
    metrics.walk(
        {"p": 0.08, "logP": -276906.0}, {"p": 0.08 + 1e-15, "logP": -276906.0 + 1e-8}, "estimates"
    )
    for i in range(2):
        metrics.walk({"leverage": 0.25}, {"leverage": 0.25 + (i + 1) * 1e-14}, "rows/" + str(i))
    result = metrics.review(4)
    assert result["changed"] == 4
    assert result["differences"]["leverage"] == {"changed": 2, "maxAbsolute": (0.25 + 2e-14) - 0.25}
    assert set(result["differences"]) == {"estimates/p", "estimates/logP", "leverage"}
    for field, x, y in (
        ("logP", -276906.0, -276906.0 + 2e-6),
        ("p", 1e-12, 2e-12),
        ("record", 119999, 120000),
        ("leverage", 0.25, 0.251),
        ("residual", 1.0, float("nan")),
        ("influential", False, 0),
    ):
        try:
            metric = Differences()
            metric.walk({field: x}, {field: y}, "rows/119999")
            metric.review(1)
        except AssertionError:
            continue
        raise AssertionError("Invalid architecture comparison survived for " + field)


def check(directory):
    check_portability()
    generate(directory)
    with lab() as c:
        studies = inspect(c, directory)
    assert set(studies) == set("ABC")
    for name, item in studies.items():
        assert item["report"]["state"] == "exact match" and item["before"] == item["after"]
        check_details(name, item)
        independent = item["independent"]
        assert independent["rows"] == dict(A=0, B=7, C=120000)[name]
        assert independent["diagnostics"] == dict(fields=dict(A=0, B=35, C=840000)[name], changed=0)
        assert independent["estimates"]["changed"] == 0
        current = {p.name: p.read_bytes() for p in (directory / name).iterdir()}
        metrics = audit(name, stored(name), current)
        execution = dict(metrics["configuration"], sha256=digest(current["environment.json"]))
        assert item["executions"] == [execution, execution]
        assert metrics["core"] == item["before"]
        assert metrics["diagnosticsSHA256"] == independent["destinationDetails"]
        assert len(metrics["estimateBits"]) == metrics["estimates"]["changed"]
        print("Synthetic comparison", name, json.dumps(metrics, sort_keys=True, allow_nan=False))

    # Keep the input intact. Only mutate the independent in-memory copy.
    parts = {p.name: p.read_bytes() for p in (directory / "C").iterdir()}
    label = "diagnostics.jsonl"

    lines = parts[label].splitlines(keepends=True)
    assert len(lines) == 120000
    row = json.loads(lines[-1])
    assert row["record"] == 120000
    row["residual"] += 1e-4
    lines[-1] = json.dumps(row).encode() + b"\n"
    parts[label] = b"".join(lines)
    result = json.loads(parts["result.json"])
    result["hashes"]["diagnostics"] = digest(parts[label])
    parts["result.json"] = json.dumps(result).encode()
    try:
        reference("C", parts)
    except AssertionError as mismatch:
        assert mismatch.args == ((row["residual"], 1),)
    else:
        raise AssertionError("Last-row change survived an independent calculation")

    # A report may retain only 64 examples. A later failure still counts.
    tested = Layer()
    for i in range(99):
        tested.walk({"residual": 0.0}, {"residual": 1e-13}, f"diagnostics/{i}")
    tested.walk({"residual": 0.0}, {"residual": 1e-4}, "diagnostics/99")
    assert tested.changed == 100 and tested.failed == 1 and len(tested.examples) == 64
    assert not tested.examples["diagnostics/99/residual"][-1]
    print("Independent export checks covered 120,007 diagnostic rows and rejected a last-row edit")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-exchange-") as temp:
        check(Path(temp) / "transfers")
