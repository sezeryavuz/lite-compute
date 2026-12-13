"""Validate the evidence register offline. Old results never imply a new pass."""

# SPDX-License-Identifier: Apache-2.0
import json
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
        if label in {"Experiment", "Area", "---"}:
            continue
        assert label and label not in records and result
        assert status in {"passed", "failed", "untested", "blocked"}
        assert re.fullmatch("[0-9a-f]{7,40}", rev)
        records[label] = rev, status
    assert records
    return records


def host_trial(path, browser=False):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows[-1]["status"] == "verified", path.name
    expected = 3 if browser else 4
    usage = [r["resources"] for r in rows if "resources" in r]
    assert len(usage) == expected and all(0 < t["cgroupPeak"] <= 2**30 for t in usage)
    total = sum(t["duration"] for t in usage)
    print(
        path.name,
        "cgroup mean",
        round(sum(t["duration"] * t["meanMemory"] for t in usage) / total),
        "peak",
        max(t["cgroupPeak"] for t in usage),
        "CPU seconds",
        sum(t["cpuUs"] for t in usage) / 1e6,
        "elapsed",
        round(total, 5),
    )
    return {key: value for row in rows for key, value in row.items() if key != "resources"}


def check_recovery(directory):
    observed = []
    for service in sorted(directory.glob("hosted-current-*.jsonl")):
        revision = service.stem.split("-")[-1]
        assert re.fullmatch("[0-9a-f]{7,40}", revision)
        for before, after in (("hosted-current-", "browser-current-"), ("hosted-", "browser-upgrade-")):
            s = host_trial(directory / (before + revision + ".jsonl"))
            b = host_trial(directory / (after + revision + ".jsonl"), browser=True)
            assert s["memoryMeasured"] and s["initialBytes"] <= 10 * 2**20
            assert s["ready"] <= 5 and s["recovered"]["revalidated"] == 4
            if "dimensions" in s:
                assert s["dimensions"] == dict(
                    designColumns=32, matrixColumns=16, vectorRows=150000, vectorCells=1000000
                )
            assert s["overload"]["duplicates"] == 20 and s["overload"]["ack"] <= 1
            assert s["overload"]["stopped"] <= 2
            assert s["overload"]["capacity"] == {"active": 1, "queued": 4, "slotsUsed": 1}
            assert s["boundaries"] == {"designRows": 125000, "cells": 1000000, "sourceWidth": 128}
            assert all(
                s[k] > 0 for k in ("backupBytes", "replacement1", "replacement2", "rollbackSeconds")
            )
            assert set(s["studies"]) == set(s["replays"]) == {"A", "B", "C"}
            if before == "hosted-":
                assert s["migration"]["applied"] and b["migration"]["applied"]
            for step in ("browser", "replay"):
                runs = b[step]["runs"]
                assert b[step]["errors"] == [] and len(runs) == 3
                for item, name, counts in zip(
                    runs, "ABC", ((7, 6, 5), (10, 9, 7), (120000,) * 3), strict=True
                ):
                    assert item["core"] == s["studies"][name]["core"]
                    assert re.fullmatch("[0-9a-f]{64}", item["core"])
                    assert item["counts"] == dict(zip(("total", "selected", "used"), counts, strict=True))
                    if step == "replay":
                        assert item["state"] == "exact match"
        observed.append(revision)
    assert observed
    return observed


if __name__ == "__main__":
    observed = check_recovery(Path("docs/evidence"))
    data = Path("docs/acceptance.md").read_text()
    rows = register(data)
    current = register(Path("docs/status.md").read_text())
    assert current["HP6 small service"][0] in observed
    for area in (
        "Motion and exact summaries",
        "Tukey and Kramer",
        "Games–Howell",
        "Offline transfer",
        "Scientific approval",
        "Security and rights approval",
        "Reference machines",
        "Signed build and release",
    ):
        assert area in current, area
    for gate in range(1, 7):
        assert any(label.startswith(f"HP{gate} ") for label in current), gate
    for bad in ("pending", "", "assumed", "almost passed"):
        try:
            register(data.replace("| passed |", f"| {bad} |", 1))
        except AssertionError:
            continue
        raise AssertionError("Ambiguous result accepted")
    if subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"]).strip() == b"false":
        commits = subprocess.check_output(["git", "rev-list", "HEAD"]).decode().splitlines()
        for revision in {rev for rev, _ in (*rows.values(), *current.values())}:
            assert sum(c.startswith(revision) for c in commits) == 1, revision
    print("Current checks by status", dict(Counter(status for _, status in current.values())))
    print("Historical experiments by status", dict(Counter(status for _, status in rows.values())))
