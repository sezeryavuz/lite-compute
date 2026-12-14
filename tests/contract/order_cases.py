"""Load the frozen order-statistic targets without importing the generator."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from fractions import Fraction as Q
from pathlib import Path

raw = (Path(__file__).resolve().parents[2] / "testdata/order-statistics.json").read_bytes()
assert (
    hashlib.sha256(raw).hexdigest() == "3ca202dfd411cfbf02af463d1f49684b3d2e54e2bb3c6224a95daca12d67e980"
)
facts = json.loads(raw)
samples = facts["groups"]
probabilities = [float(Q(p)) for p in facts["probabilities"]]
