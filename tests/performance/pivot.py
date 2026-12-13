"""Repeat the maximum width pivot in a single private laptop library."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "contract"))
from budget import pivots
from client import Client, service
from sample import Sample

with tempfile.TemporaryDirectory(prefix="lite-compute-dev-width-") as tmp:
    root = Path(tmp) / "library"
    with service(root, profile="laptop") as (host, code, proc):
        client = Client(host, code)
        for i in range(12):
            with Sample(proc.pid, root) as sample:
                pivots(client)
            assert sample.peak["worker"] > 0
            print(json.dumps({"repetition": i + 1, **sample.peak}), flush=True)
