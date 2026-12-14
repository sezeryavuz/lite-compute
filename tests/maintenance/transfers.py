"""Simulate build-input transfers offline. Never contact an archive host."""

# SPDX-License-Identifier: Apache-2.0
import contextlib
import hashlib
import io
import os
import subprocess
import sys
import tempfile
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packaging"))
import runtime

url = "https://example.invalid/pinned.tar.gz"
material = b"synthetic build input"
digest = hashlib.sha256(material).hexdigest()
timeout = (35, b"curl: (35) Recv failure: Operation timed out\n")


class Interrupted(io.BytesIO):
    def read(self, size):
        if self.tell():
            raise TimeoutError("CANARY")
        return super().read(size)


def exercise(root, outcomes, expected=None, *, python=False, offline=False, cached=None):
    archive = root / "input"
    if cached is not None:
        archive.write_bytes(cached)
    attempts = []
    transcript = io.StringIO()

    def outcome():
        index = len(attempts)
        attempts.append(index)
        return outcomes[index]

    def transfer(command, *, check, stderr):
        assert check and stderr == subprocess.PIPE
        assert command[:2] == ["curl", "-q"]
        for flag in ("--proto", "--proto-redir"):
            assert command[command.index(flag) + 1] == "=https"
        for flag, limit in (("--connect-timeout", "30"), ("--retry", "3"), ("--retry-max-time", "180")):
            assert command[command.index(flag) + 1] == limit
        assert "--retry-all-errors" not in command
        assert "-k" not in command and "--insecure" not in command
        assert command[-3:-1] == [url, "-o"]
        destination = Path(command[-1])
        assert destination.parent.parent == root and not destination.exists()
        item = outcome()
        if type(item) is tuple:
            destination.write_bytes(b"unverified prefix")
            code, reason = item
            raise subprocess.CalledProcessError(code, command, stderr=reason)
        if item in ("linked", "hardlinked"):
            other = destination.with_name("candidate")
            other.write_bytes(material)
            if item == "linked":
                destination.symlink_to(other.name)
            else:
                destination.hardlink_to(other)
        else:
            destination.write_bytes(item)

    class Opener:
        def open(self, address, timeout):
            assert address == url and 0 < timeout <= 90
            item = outcome()
            if isinstance(item, Exception):
                raise item
            return item if isinstance(item, Interrupted) else io.BytesIO(item)

    try:
        with (
            patch.dict(os.environ, {"LC_OFFLINE": "1" if offline else "", "LC_SETUP_TIMING": ""}),
            patch.object(runtime.shutil, "which", return_value=None if python else "curl"),
            patch.object(runtime.subprocess, "run", side_effect=transfer),
            patch.object(runtime.urllib.request, "build_opener", return_value=Opener()),
            patch.object(runtime.time, "sleep") as pause,
            contextlib.redirect_stdout(transcript),
            contextlib.redirect_stderr(transcript),
        ):
            try:
                runtime.fetch(archive, url, digest)
            except SystemExit as exc:
                assert expected and expected in str(exc), type(exc)
                assert all(key not in str(exc) for key in [str(root), url, "CANARY"])
                assert archive.exists() == (cached is not None)
                if cached is not None:
                    assert archive.read_bytes() == cached
            else:
                assert expected is None and archive.read_bytes() == material
            assert len(attempts) == len(outcomes), len(attempts)
            assert pause.call_count == int(len(outcomes) == 2)
        assert not transcript.getvalue()
        assert all(p == archive for p in root.iterdir())
    finally:
        archive.unlink(missing_ok=True)


def schemes(root):
    for refused in ["http://example.invalid/data", "file:///data", "//example.invalid/file"]:
        try:
            runtime.HTTPSOnly().redirect_request(None, None, 302, "", {}, refused)
        except ValueError:
            pass
        else:
            raise AssertionError("Redirect left HTTPS")
        try:
            runtime.download(root / "input", refused)
        except SystemExit as exc:
            assert str(exc) == "Build inputs require HTTPS"
        else:
            raise AssertionError("Scheme not rejected")


def run(root):
    with (
        patch.object(runtime.subprocess, "run", side_effect=AssertionError("Unexpected transfer")),
        patch.object(
            runtime.urllib.request, "build_opener", side_effect=AssertionError("Unexpected request")
        ),
    ):
        schemes(root)
    exercise(root, [timeout, material])
    exercise(root, [timeout, timeout], "timed out")
    exercise(root, [timeout, b"altered"], "digest mismatch")
    exercise(root, [(35, b"invalid certificate CANARY")], "HTTPS")
    exercise(root, [(60, b"certificate verification failed CANARY")], "HTTPS")
    exercise(root, [(35, b"certificate issue\ncurl: (35) Recv failure: Operation timed out")], "HTTPS")
    exercise(root, [(22, b"HTTP error CANARY")], "HTTPS")
    exercise(root, [(28, b"timed out CANARY")], "timed out")
    exercise(root, [b"altered"], "digest mismatch")
    exercise(root, [urllib.error.URLError(TimeoutError()), material], python=True)
    exercise(root, [Interrupted(b"partial"), material], python=True)
    exercise(root, ["linked"], "digest mismatch")
    exercise(root, ["hardlinked"], "digest mismatch")
    exercise(root, [TimeoutError(), TimeoutError()], "timed out", python=True)
    exercise(root, [urllib.error.URLError("CANARY")], "HTTPS", python=True)
    exercise(root, [], offline=True, cached=material)
    exercise(root, [], "Missing archive", offline=True)
    exercise(root, [], "digest mismatch", cached=b"unverified prefix")
    print("18 build transfers and six scheme checks passed including TLS interruption and denied retries")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-download-") as temp:
        run(Path(temp))
