"""Keep out-of-budget observations and require the normal reporter to reject them."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import subprocess
import sys
from pathlib import Path

from report import report

root = Path(__file__).resolve().parents[2]
archive = root / "docs/evidence"
record = archive / "exceeded-mac-96218f9.jsonl"
assert set(archive.glob("exceeded-*.jsonl")) == {record}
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
