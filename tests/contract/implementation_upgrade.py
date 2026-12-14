"""Check a change of implementation with the same study recipes and disk format."""

# SPDX-License-Identifier: Apache-2.0
import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
from client import Client, service
from host_client import check, migrated, primary
from update_pair import check_layers, historical_methods
from upgrade import admin


def choices():
    with patch.dict(os.environ, {}, clear=True):
        assert not historical_methods("current", "current")
        assert historical_methods("prior", "current")
    with patch.dict(os.environ, LC_PRIOR_METHODS="current"):
        assert not historical_methods("prior", "current")
    for first, value in [("current", "current"), ("prior", ""), ("prior", "unknown")]:
        with patch.dict(os.environ, LC_PRIOR_METHODS=value):
            try:
                historical_methods(first, "current")
            except ValueError:
                continue
            raise AssertionError("Invalid recovery mode accepted")


def trial(folder, before, after):
    data = folder / "library"
    with service(data, executable=before) as (host, code, _):
        studies = primary(Client(host, code))
    target = folder / "unneeded"
    status = json.loads(admin(after, folder, "migrate", "--data", data, "--out", target))
    assert status == dict(applied=False, previous=2, schema=2)
    assert not target.exists()
    with service(data, False, executable=after) as (host, code, _):
        evidence = migrated(Client(host, code), studies)
        check_layers(evidence)
        for case, result in evidence.items():
            print(case, result["retained"], result["differences"])
    with service(data, False, executable=after) as (host, code, _):
        check(Client(host, code), studies)
    print("Original run IDs and hashes intact after restart.")


if __name__ == "__main__":
    choices()
    old, new = (Path(v).resolve(strict=True) for v in sys.argv[1:])
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-preserved-") as tmp:
        trial(Path(tmp), old, new)
