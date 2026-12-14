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


def check(directory):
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
