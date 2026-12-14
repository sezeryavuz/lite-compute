"""Keep out-of-budget observations and require the normal reporter to reject them."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from report import check_charge, report

root = Path(__file__).resolve().parents[2]
archive = root / "docs/evidence"
record = archive / "exceeded-mac-96218f9.jsonl"
spill = archive / "exceeded-spill-96218f9.jsonl"
windowed = archive / "exceeded-spill-403d624.jsonl"
assert set(archive.glob("exceeded-*.jsonl")) == {record, spill, windowed}
assert hashlib.sha256(record.read_bytes()).hexdigest() == (
    "5ba95a7aec72da3d90b07b7a404d756a4b00b5ce12a0c6c7940160bd5790e094"
)
entries = list(report(record))
assert len(entries) == 6
for item in entries:
    assert item["revision"] == "96218f98fa4c242e4ea2f2bf92891974b9721529"
    assert item["profile"] == "laptop" and item["trials"] == 30
    assert item["exceeded"] == (["fit"] if item["workload"] == "C" else [])
(c,) = [r for r in entries if r["workload"] == "C"]
assert c["seconds"]["fit"] == dict(median=3.933438, p95=6.808153, maximum=8.061669)
command = [sys.executable, "-B", str(Path(__file__).with_name("report.py")), str(record)]
result = subprocess.run(command, capture_output=True, text=True, check=False)
assert result.returncode == 1 and result.stderr.strip() == "Limits exceeded for fit"
print("Retained laptop timing failure reproduced at the original p95 threshold")

assert hashlib.sha256(spill.read_bytes()).hexdigest() == (
    "a05617448db76d25b5d450f57e19ed2e81518e49cb6f7c8e6edacd7f6bef42a5"
)
warm, first, stopped, instrumented = [json.loads(line) for line in spill.read_bytes().splitlines()]
assert warm["warmup"] and not first["warmup"] and stopped["trial"] == 2
expected = json.loads((root / "testdata/spill.json").read_bytes())
for row in (warm, first, stopped, instrumented):
    assert row["revision"] == c["revision"]
    stages = {item["stage"]: item for item in row["events"]}
    assert stages["designLimit"]["code"] == "DESIGN_LIMIT"
    for name, values in expected.items():
        assert all(stages[name][k] == v for k, v in values.items())
assert all(0 < row["peak"]["cgroupPeak"] <= 2**30 for row in (warm, first))
assert stopped["failed"] and "peak" not in stopped
assert instrumented["failed"] and instrumented["warmup"]
assert instrumented["charges"]["source"]["peak"] < 2**30
assert instrumented["charges"]["upload"]["peak"] == 1073979392
try:
    check_charge(instrumented)
except AssertionError:
    pass
else:
    raise AssertionError("A high-water failure was accepted")
print("Interrupted spill series and separate instrumented upload failure retained")

assert hashlib.sha256(windowed.read_bytes()).hexdigest() == (
    "aed451325f35f93c4ac04f1132f0e237ee81027d36bd217bff3927227f048456"
)
warm, missed = [json.loads(line) for line in windowed.read_bytes().splitlines()]
assert warm["warmup"] and warm["trial"] == 0 and not missed["warmup"] and missed["trial"] == 1
check_charge(warm)
for row in (warm, missed):
    assert row["revision"] == "403d624c750201aca18ebd0e73b352e655b686fe"
    assert row["image"] == warm["image"] and row["binary"] == warm["binary"]
    assert row["raw"] == json.loads((root / "testdata/spill-bytes-laptop.json").read_bytes())["raw"]
    assert row["clean"] and row["peak"]["spill"] > 0
    stages = {item["stage"]: item for item in row["events"]}
    assert stages["designLimit"]["code"] == "DESIGN_LIMIT"
    for name, values in expected.items():
        assert all(stages[name][k] == v for k, v in values.items())
assert missed["failed"] and missed["charges"]["source"]["peak"] < 2**30
sample = missed["charges"]["upload"]
assert sample["limit"] == 2**30
assert sample["peak"] == missed["peak"]["cgroupPeak"] == sample["limit"] + 909312
assert sample["memory"]["file"] == 1028587520
assert all(v["events"]["oom"] == v["events"]["oom_kill"] == 0 for v in missed["charges"].values())
try:
    check_charge(missed)
except AssertionError:
    pass
else:
    raise AssertionError("Windowed staging must still meet the whole-container ceiling")
print("Upload with page advice on a buffered loop device exceeded the limit by 909,312 bytes")
