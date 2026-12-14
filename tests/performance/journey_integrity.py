"""Constrain timed evidence to the synthetic studies and retain exact answer checks."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import re
from pathlib import Path

from estimate_digest import exported
from timed_answers import check_fields

root = Path(__file__).resolve().parents[2]
sources = (
    "tests/contract/client.py",
    "tests/contract/models.py",
    "tests/contract/comparisons.py",
    "tests/contract/domain.py",
    "tests/contract/motion.py",
    "tests/contract/formats.py",
    "tests/contract/transform.py",
    "tests/science/motion_diagnostics.py",
    "tests/science/reference.tsv",
    "tests/science/factorial_tails.tsv",
    "tests/performance/timed_answers.py",
    "tests/performance/estimate_digest.py",
    "tests/performance/hosted.py",
    "tests/performance/host_client.py",
    "tests/performance/sample.py",
    "tests/performance/workloads.py",
    "tests/performance/report.py",
    "tests/performance/service_meter.py",
    "tests/performance/spill.py",
    "tests/performance/journey_integrity.py",
    "testdata/legacy.json",
    "testdata/motion.json",
    "testdata/vectors.json",
    "testdata/study-bytes.json",
    "web/examples/assay.csv",
    "web/examples/motion.csv",
)


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def instruments():
    return digest({name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in sources})


def matches(name, estimates, expected):
    if name not in ("B", "C", "C64"):
        assert estimates is None
        return
    # Check the scientific values against independent targets first. The
    # exact worker digest then binds the observations at their own precision.
    check_fields(name, estimates)
    assert exported(name[0], estimates) == expected


def observed(name, run, executable):
    from spill import identity

    result = run["result"]
    env = run["environment"]
    build = identity(executable)
    assert env["build"] == build["revision"]
    target = env["os"] + "-" + env["arch"]
    assert target in ("linux-amd64", "linux-arm64", "darwin-arm64")
    values = result["estimates"] if name in ("B", "C", "C64") else None
    matches(name, values, result["hashes"]["core"])
    return dict(binary=build["binary"], instruments=instruments(), target=target, answer=values)


def series(rows, *, require_current=False):
    # Preserve the earlier observations as measured. They contain no
    # independent numerical payload. Never infer one from a digest.
    first = rows[0]
    history = json.loads(Path(__file__).with_name("journey_history.json").read_bytes())
    archived = history.get(first["revision"], {}).get(first["profile"])
    if archived is not None:
        assert not require_current
        assert digest(rows) == archived
        return
    system = first["target"]
    assert system in ("linux-amd64", "linux-arm64", "darwin-arm64")
    if first["profile"] == "small":
        assert system.startswith("linux-")
    if require_current:
        assert first["instruments"] == instruments()
    for key in ("binary", "instruments"):
        assert re.fullmatch("[0-9a-f]{64}", first[key])
    for row in rows:
        assert all(row[k] == first[k] for k in ("binary", "target", "instruments"))
        matches(row["workload"], row["answer"], row["core"])


def unique_observations(rows):
    # Do not let a copied point with a changed sequence number count as
    # another trial. This consistency check cannot authenticate a capture.
    seen = set()
    for row in rows:
        stamp = digest(
            [row["workload"], row["ready"], row["seconds"], row["peak"], row.get("cpuSeconds")]
        )
        assert stamp not in seen
        seen.add(stamp)
