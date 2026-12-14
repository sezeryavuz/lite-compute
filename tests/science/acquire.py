"""Fetch and verify external standards for testing. Never put them in packages."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

base = Path(__file__).resolve().parent
spec = json.loads((base / "strd.json").read_text())
target = base.parents[1] / "build" / "standards"
target.mkdir(parents=True, exist_ok=True)
if set(spec) != {"NumAcc4", "Norris", "Longley", "AtmWtAg"}:
    raise SystemExit("Review changes to the reference set")
for case, item in spec.items():
    file = target / (case + ".dat")
    path = item["path"]
    if not re.fullmatch(r"[a-zA-Z0-9/]+[.]dat", path):
        raise SystemExit("Review standard path")
    if file.exists():
        data = file.read_bytes()
    elif os.environ.get("LC_OFFLINE"):
        raise SystemExit("Missing verified standard")
    else:
        data = subprocess.check_output(
            [
                "curl",
                "-q",
                "--proto",
                "=https",
                "--retry",
                "3",
                "--max-time",
                "30",
                "--max-filesize",
                "1048576",
                "-fsS",
                "https://www.itl.nist.gov/div898/strd/" + path,
            ]
        )
    if hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise SystemExit("Standard changed. Preserve the existing reference.")
    if not file.exists():
        with file.open("xb") as out:
            out.write(data)
    print(case, "verified")
