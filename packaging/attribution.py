"""Compare installed notices to the reviewed license inventory."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import stat
import sys
from pathlib import Path

inventory = json.loads(Path(__file__).with_name("licenses.json").read_text())


def regular_digest(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Expected a single regular file")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def exact_tree(root, expected):
    """Compare files, directories and hashes before an archive is opened."""
    directories = {p.as_posix() for name in expected for p in Path(name).parents}
    files = set()

    def visit(folder):
        relative = folder.relative_to(root).as_posix()
        if relative not in directories or not stat.S_ISDIR(folder.lstat().st_mode):
            raise ValueError("Unreviewed directory")
        for entry in folder.iterdir():
            name = entry.relative_to(root).as_posix()
            if name in directories:
                visit(entry)
            elif name not in expected or regular_digest(entry) != expected[name]:
                raise ValueError("Unreviewed file or digest")
            else:
                files.add(name)

    visit(root)
    if files != expected.keys():
        raise ValueError("Missing reviewed file")


def check_licenses(root, target, *, go, standalone):
    if target not in inventory["wheels"]:
        raise ValueError("Unknown license target")
    base = root / "licenses"
    modules = set(inventory["modules"])
    if target in ("linux-amd64", "linux-arm64"):
        modules -= {"github.com/mattn/go-isatty@v0.0.24", "github.com/ncruces/go-strftime@v1.1.0"}
    # The image verifies its two build stages separately. Native bundles
    # must carry both trees. Reject any additional file or subdirectory.
    expected = {}
    if go or (base / "Go").exists():
        expected.update({m + "/LICENSE": inventory["modules"][m]["sha256"] for m in modules})
        expected.update(
            {
                name: sha
                for name, sha in inventory["additional"].items()
                if name.startswith("Go/") or name.rsplit("/", 1)[0] in modules
            }
        )
    if standalone or (base / "standalone").exists():
        expected.update(
            {name: sha for name, sha in inventory["additional"].items() if name.startswith("standalone/")}
        )
    exact_tree(base, expected)


def verify_go(root, target):
    check_licenses(root, target, go=True, standalone=False)


def verify_wheels(root, target):
    check_licenses(root, target, go=False, standalone=True)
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
    for name in ["LICENSE", "NOTICE", "THIRD_PARTY.md"]:
        if regular_digest(root / name) != regular_digest(Path(name)):
            raise ValueError("Missing or changed project attribution")


if __name__ == "__main__":
    if sys.argv[2] == "go":
        verify_go(Path(sys.argv[1]), sys.argv[3])
    else:
        verify_wheels(Path(sys.argv[1]), sys.argv[2])
