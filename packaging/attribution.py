"""Compare installed notices to the reviewed license inventory."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import sys
from pathlib import Path

inventory = json.loads(Path(__file__).with_name("licenses.json").read_text())


def verify_go(root, target):
    seen = set()
    for path in (root / "licenses").rglob("LICENSE"):
        name = path.parent.relative_to(root / "licenses").as_posix()
        if "@" not in name:
            continue
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != inventory["modules"].get(
            name, {}
        ).get("sha256"):
            raise ValueError("Unreviewed module license")
        seen.add(name)
    expected = set(inventory["modules"])
    if target in ("linux-amd64", "linux-arm64"):
        expected -= {"github.com/mattn/go-isatty@v0.0.24", "github.com/ncruces/go-strftime@v1.1.0"}
    if target not in inventory["wheels"] or seen != expected:
        raise ValueError("Module license set differs")


def verify_wheels(root, target):
    found = {}
    for d in (root / "python/lib/python3.13/site-packages").glob("*.dist-info"):
        p = d / "licenses"
        if not p.is_dir():
            p = d / "LICENSE.txt"
        files = [p] if p.is_file() else sorted(f for f in p.rglob("*") if f.is_file())
        h = hashlib.sha256()
        for f in files:
            if f.is_symlink():
                raise ValueError("Unexpected license link")
            h.update(
                f.relative_to(d).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest()
            )
        found[d.name] = dict(licenseTree=h.hexdigest(), files=len(files))
    if found != inventory["wheels"][target]:
        raise ValueError("Missing or unreviewed wheel license")
    for name in ["LICENSE", "NOTICE", "licenses/standalone/LICENSE.cpython.txt", "THIRD_PARTY.md"]:
        if not (root / name).is_file():
            raise ValueError("Missing attribution")


if __name__ == "__main__":
    if sys.argv[2] == "go":
        verify_go(Path(sys.argv[1]), sys.argv[3])
    else:
        verify_wheels(Path(sys.argv[1]), sys.argv[2])
