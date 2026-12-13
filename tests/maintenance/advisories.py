"""Check public metadata for pinned wheels without submitting a project manifest."""

# SPDX-License-Identifier: Apache-2.0
import json
import re
import subprocess
from collections import defaultdict
from pathlib import Path

pins = defaultdict(set)
for target, items in json.loads(Path("packaging/runtime.lock.json").read_text()).items():
    for checksum, url in items:
        if url.endswith(".whl"):
            package, version = url.split("/")[-1].split("-")[:2]
            pins[package, version].add(checksum)
for line in Path("tests/maintenance/requirements.txt").read_text().replace("\\\n", " ").splitlines():
    if "==" in line:
        name, version = line.split()[0].split("==")
        pins[name, version].update(re.findall(r"sha256:([0-9a-f]{64})", line))
expected = {
    "numpy",
    "scipy",
    "duckdb",
    "PyYAML",
    "greenlet",
    "playwright",
    "pyee",
    "typing-extensions",
    "ruff",
    "jsonschema-rs",
}
if {pkg for pkg, _ in pins} != expected:
    raise SystemExit("Review the dependency list")
for (name, version), checksums in sorted(pins.items()):
    if not checksums or not re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+", version):
        raise SystemExit("Review release version or digest")
    data = json.loads(
        subprocess.check_output(
            [
                "curl",
                "-q",
                "--proto",
                "=https",
                "-fsS",
                "--max-time",
                "30",
                "--retry",
                "3",
                f"https://pypi.org/pypi/{name}/{version}/json",
            ]
        )
    )
    available = {v["digests"]["sha256"] for v in data["urls"] if not v["yanked"]}
    if not checksums <= available or data["info"]["version"] != version:
        raise SystemExit(f"Review changed or withdrawn wheel for {name}")
    if any(not v.get("withdrawn") for v in data["vulnerabilities"]):
        raise SystemExit(f"Review the advisories for {name} {version}")
    print(name, version, "wheel hashes and published PyPI advisories checked")
