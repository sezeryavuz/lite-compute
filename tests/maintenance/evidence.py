"""Validate the evidence register offline. Old results never imply a new pass."""

# SPDX-License-Identifier: Apache-2.0
import re
import subprocess
from collections import Counter
from pathlib import Path


def register(data):
    records = {}
    for line in data.splitlines():
        if not line.startswith("|"):
            continue
        label, rev, status, result = [s.strip() for s in line.strip("|").split("|")]
        if label in {"Experiment", "---"}:
            continue
        assert label and label not in records and result
        assert status in {"passed", "failed", "untested", "blocked"}
        assert re.fullmatch("[0-9a-f]{7,40}", rev)
        records[label] = rev, status
    assert records
    return records


if __name__ == "__main__":
    data = Path("docs/acceptance.md").read_text()
    rows = register(data)
    for bad in ("pending", "", "assumed", "almost passed"):
        try:
            register(data.replace("| passed |", f"| {bad} |", 1))
        except AssertionError:
            continue
        raise AssertionError("Ambiguous result accepted")
    if subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"]).strip() == b"false":
        commits = subprocess.check_output(["git", "rev-list", "HEAD"]).decode().splitlines()
        for revision in {rev for rev, _ in rows.values()}:
            assert sum(c.startswith(revision) for c in commits) == 1, revision
    print("Historical experiments by status", dict(Counter(status for _, status in rows.values())))
