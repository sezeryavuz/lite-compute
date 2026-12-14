"""Check compiler bootstrap without executing a compiler or accessing the network."""

# SPDX-License-Identifier: Apache-2.0
import contextlib
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packaging"))
import install
import runtime


def archive_bytes():
    # Inert markers under toolchain-style names, all in a disposable tree.
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tf:
        for name, mode in (
            ("go/bin/go", 0o755),
            ("go/pkg/tool/link", 0o755),
            ("go/src/example.go", 0o644),
        ):
            item = tarfile.TarInfo(name)
            item.mode = mode
            item.size = len(name)
            tf.addfile(item, io.BytesIO(name.encode()))
    return data.getvalue()


def rejected(call):
    try:
        call()
    except (ValueError, OSError, subprocess.CalledProcessError, SystemExit):
        return
    raise AssertionError("Unverified compiler accepted")


def test(root):
    data = archive_bytes()
    pin = hashlib.sha256(data).hexdigest()
    location = root / "tools" / "test"
    archive = root / "compiler.tar.gz"
    url = "https://test.invalid/isolated-bootstrap"

    def prepare():
        install.prepare_compiler(location, archive, url, pin)

    for bad in (None, data[:-1], data + b"a"):
        if bad is not None:
            archive.write_bytes(bad)
        rejected(prepare)
        assert not location.exists()
    archive.write_bytes(data)
    with patch.object(install, "run", side_effect=subprocess.CalledProcessError(1, "tar")):
        rejected(prepare)
    assert not location.exists() and not list(location.parent.iterdir())
    prepare()
    prepare()

    for path in ("go/bin/go", "go/pkg/tool/link", "go/src/example.go"):
        f = location / path
        raw = f.read_bytes()
        f.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
        rejected(prepare)
        assert f.read_bytes() != raw
        f.write_bytes(raw)
        old = f.stat().st_mode
        f.chmod(old ^ 0o100)
        rejected(prepare)
        f.chmod(old)
        extra = root / "alias"
        extra.hardlink_to(f)
        rejected(prepare)
        extra.unlink()
        f.rename(extra)
        rejected(prepare)
        f.symlink_to(extra)
        rejected(prepare)
        f.unlink()
        extra.rename(f)
    for name in ("extra", "go/bin/unlisted"):
        f = location / name
        f.write_bytes(b"unexpected")
        rejected(prepare)
        assert f.exists()
        f.unlink()
    for f in (location / "go/bin", location, location.parent, archive):
        other = root / "backup"
        f.rename(other)
        f.symlink_to(other)
        rejected(prepare)
        assert f.is_symlink()
        f.unlink()
        other.rename(f)
    unknown = root / "alias"
    unknown.hardlink_to(archive)
    rejected(prepare)
    unknown.unlink()
    prepare()

    # The only download here uses a local stub. Require opt-in timings to
    # omit the address, path and file contents, including on failure.
    archive.unlink()
    out = io.StringIO()
    with (
        patch.dict(os.environ, {"LC_OFFLINE": "", "LC_SETUP_TIMING": "1"}),
        contextlib.redirect_stdout(out),
    ):

        def local_copy(cmd, check, stderr):
            assert stderr is subprocess.PIPE
            assert check is True and cmd[0] == "curl" and cmd[-2] == "-o"
            shutil.copyfile(other, cmd[-1])

        with (
            patch.object(runtime.shutil, "which", return_value="curl"),
            patch.object(runtime.subprocess, "run", local_copy),
        ):
            other.write_bytes(data[:-1])
            rejected(prepare)
            assert not archive.exists() and out.getvalue() == ""
            other.write_bytes(data)
            runtime.fetch(archive, url, pin)
            runtime.fetch(archive, url, pin)
            assert archive.read_bytes() == data
        prepare()
    assert str(root) not in out.getvalue() and url not in out.getvalue()
    rows = [json.loads(x.removeprefix("Setup timing ")) for x in out.getvalue().splitlines()]
    assert len(rows) == 2
    for row in rows:
        n = row.pop("nanoseconds")
        assert type(n) is int and n > 0
    assert rows == [dict(step="download", bytes=len(data), sha256=pin), dict(step="compiler")]
    print("Compiler cache, interrupted unpack, input integrity and setup timing checks passed")


def calculations(root):
    # Substitute a process result. Neither a silent success nor a partial
    # confirmation is a usable installation check.
    program = root / "synthetic"
    answer = b"Synthetic Welch check passed. Seven observations gave B minus A = 2 mg/L and df = 5.\n"
    cmd = [program, "probe", "--numerics"]
    output = io.StringIO()
    with (
        patch.dict(os.environ, {"LC_SETUP_TIMING": "1"}),
        patch.object(install.subprocess, "run") as call,
        contextlib.redirect_stdout(output),
    ):
        for status, body, error in [
            (0, b"", b""),
            (1, answer, b""),
            (0, answer[:-1], b""),
            (0, answer + b"unexpected", b""),
            (0, answer, b"unexpected"),
        ]:
            call.return_value = subprocess.CompletedProcess(cmd, status, body, error)
            try:
                install.check_numerics(program)
            except SystemExit as failure:
                assert str(failure).startswith("Installation check failed.")
                assert "unexpected" not in str(failure)
            else:
                raise AssertionError("Incomplete confirmation accepted")
        for reason in (OSError(), subprocess.TimeoutExpired(cmd, 300)):
            call.side_effect = reason
            try:
                install.check_numerics(program)
            except SystemExit as failure:
                assert str(failure).startswith("Installation check unavailable.")
            else:
                raise AssertionError("Absent numerical check accepted")
        assert not output.getvalue()
        call.side_effect = None
        call.return_value = subprocess.CompletedProcess(cmd, 0, answer, b"")
        install.check_numerics(program)
        assert call.call_args.args == (cmd,)
        assert call.call_args.kwargs["stdin"] == subprocess.DEVNULL
    header, text = output.getvalue().splitlines()
    assert header.startswith("Setup timing ")
    event = json.loads(header.removeprefix("Setup timing "))
    assert event["step"] == "probe" and type(event["nanoseconds"]) is int and event["nanoseconds"] > 0
    assert text.encode() + b"\n" == answer
    print("Numerical installation check requires complete confirmation. Seven refusals checked")


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-compiler-") as temp,
        patch.dict(os.environ, {"LC_OFFLINE": "1", "LC_SETUP_TIMING": ""}),
    ):
        test(Path(temp))
        calculations(Path(temp))
