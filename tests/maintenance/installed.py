"""Verify local runtime integrity before a coordinator can accept files."""

# SPDX-License-Identifier: Apache-2.0
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def probe(root, valid=False):
    env = dict(HOME=str(root.parent), PATH="/usr/bin:/bin", TMPDIR=str(root.parent))
    result = subprocess.run(
        [root / "litecompute", "probe"], env=env, capture_output=True, timeout=30, check=False
    )
    assert not result.stdout
    if valid:
        assert result.returncode == 0 and not result.stderr
        return True
    if result.returncode == 0:
        return False
    assert result.returncode == 1
    assert result.stderr.strip().startswith(b"runtime integrity unavailable")
    assert str(root).encode() not in result.stderr
    return True


def test(source, folder):
    root = shutil.copytree(source, folder / "trial", symlinks=True)
    probe(root, True)
    failures = []
    count = 0

    def check(name):
        nonlocal count
        count += 1
        if not probe(root):
            failures.append(name)

    for name in ("runtime.lock.json", "workers/main.py", "python/lib/python3.13/uuid.py"):
        path = root / name
        original = path.read_bytes()
        path.write_bytes(b"#" + original[1:] if not original.startswith(b"#") else b" " + original[1:])
        check(name + " changed")
        path.write_bytes(original)
        alias = folder / "copy"
        alias.hardlink_to(path)
        check(name + " hard link")
        alias.unlink()
        path.rename(alias)
        path.symlink_to(alias)
        check(name + " symlink")
        path.unlink()
        alias.rename(path)
    for name in ("workers/extra.py", "python/extra.py"):
        extra = root / name
        assert not extra.exists()
        extra.write_bytes(b"# Synthetic file\n")
        check(name)
        extra.unlink()
    for name in ("workers", "python"):
        path = root / name
        extra = path / "unexpected"
        extra.mkdir()
        check(name + " empty directory")
        extra.rmdir()
        other = folder / "other"
        path.rename(other)
        path.symlink_to(other)
        check(name + " linked directory")
        path.unlink()
        other.rename(path)
    probe(root, True)
    print(count, "installed runtime checks,", len(failures), "accepted changes", failures, flush=True)
    assert count == 15 and not failures
    # A special file must be rejected without waiting for another writer.
    lock = root / "runtime.lock.json"
    lock.unlink()
    os.mkfifo(lock, mode=0o600)
    assert probe(root)
    print("Non-regular dependency lock rejected without a writer")


if __name__ == "__main__":
    binary = Path(sys.argv[1]).resolve(strict=True)
    assert binary.is_file() and binary.name == "litecompute"
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-installed-") as tmp:
        test(binary.parent, Path(tmp))
