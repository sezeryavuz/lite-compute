"""Challenge bundle membership and publication using a disposable local copy."""

# SPDX-License-Identifier: Apache-2.0
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path("packaging").resolve()))
from bundle import output_directory, verify_inputs


@contextmanager
def rejected():
    try:
        yield
    except (ValueError, OSError, SystemExit):
        return
    raise AssertionError("Unexpected candidate accepted")


def modified(root, original, target):
    def verify():
        assert verify_inputs(root, target) == original

    verify()
    for key in (
        "runtime.lock.json",
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY.md",
        "licenses/standalone/LICENSE.cpython.txt",
        "licenses/Go/LICENSE",
        "licenses/modernc.org/sqlite@v1.64.0/LICENSE-SQLITE",
        "workers/guard.py",
        "python/lib/python3.13/uuid.py",
    ):
        path = root / key
        contents = path.read_bytes()
        path.write_bytes(contents + b"\n")
        with rejected():
            verify_inputs(root, target)
        path.write_bytes(contents)
    for key in (
        "workers/unlisted.py",
        "licenses/standalone/extra.txt",
        "licenses/new",
        "workers/.hidden",
    ):
        path = root / key
        assert not path.exists()
        path.write_text("# Synthetic negative case\n")
        with rejected():
            verify_inputs(root, target)
        path.unlink()
    for key in ("workers/extra", "licenses/empty", "python/unlisted"):
        path = root / key
        path.mkdir()
        with rejected():
            verify_inputs(root, target)
        path.rmdir()
    for key in ("workers", "runtime.lock.json", "python", "licenses/standalone", "litecompute"):
        path = root / key
        other = path.with_name("original")
        assert not other.exists()
        path.rename(other)
        path.symlink_to(other.name)
        with rejected():
            verify_inputs(root, target)
        path.unlink()
        other.rename(path)
    alias = root.parent / "other"
    alias.hardlink_to(root / "runtime.lock.json")
    with rejected():
        verify_inputs(root, target)
    alias.unlink()
    verify()
    print("22 unlisted, changed and linked package inputs rejected")


def publication(base):
    out = base / "dist" / "revision" / "test-target"
    try:
        with output_directory(out) as temp:
            (temp / "file").write_text("partial")
            raise RuntimeError("Interrupted assembly")
    except RuntimeError as exc:
        assert str(exc) == "Interrupted assembly"
    assert not out.exists() and not list(out.parent.iterdir())
    for _ in range(2):
        with output_directory(out) as temp:
            (temp / "file").write_text("expected")
    for mode in ("added", "changed", "missing"):
        with rejected(), output_directory(out) as temp:
            if mode != "missing":
                (temp / "file").write_text("updated" if mode == "changed" else "expected")
            if mode == "added":
                (temp / "other").write_text("extra")
        assert list(out.iterdir()) == [out / "file"]
        assert (out / "file").read_text() == "expected"
        assert list(out.parent.iterdir()) == [out]
    out.rename(base / "retained")
    out.symlink_to(base / "retained")
    with rejected(), output_directory(out) as temp:
        (temp / "file").write_text("expected")
    assert (base / "retained/file").read_text() == "expected"
    print("Incomplete, different and linked candidates refused, identical repeated output accepted")


if __name__ == "__main__":
    source = Path(sys.argv[1])
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-package-") as tmp:
        root = Path(tmp)
        original = verify_inputs(source, source.name)
        copy = shutil.copytree(source, root / "bundle", symlinks=True)
        modified(copy, original, source.name)
        publication(root)
