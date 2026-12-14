"""Fixed calculation in a disposable directory, without a server or study."""

# SPDX-License-Identifier: Apache-2.0
import subprocess
import sys
import tempfile
from pathlib import Path


def exercise(executable, folder):
    expected = b"Synthetic Welch check passed. Seven observations gave B minus A = 2 mg/L and df = 5.\n"
    home, scratch = folder / "home", folder / "scratch"
    home.mkdir()
    scratch.mkdir()
    synthetic = folder / "keep.csv"
    contents = b"unrelated,example\n01,035\n"
    synthetic.write_bytes(contents)

    def invoke(*arguments):
        result = subprocess.run(
            [executable, "probe", *arguments],
            env={"PATH": "/usr/bin:/bin", "TMPDIR": str(scratch), "HOME": str(home)},
            cwd=folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=180,
        )
        assert sorted(p.name for p in folder.iterdir()) == ["home", "keep.csv", "scratch"]
        assert synthetic.read_bytes() == contents
        assert not list(scratch.iterdir()) and not list(home.iterdir())
        assert str(folder).encode() not in result.stdout + result.stderr
        return result

    regular = invoke()
    assert regular.returncode == 0 and not regular.stdout and not regular.stderr
    for flags in (
        ("--data", str(synthetic)),
        ("--numerics", "keep.csv"),
        ("--unknown",),
        ("--numerics", "--numerics"),
    ):
        denied = invoke(*flags)
        assert denied.returncode == 1 and not denied.stdout
        assert denied.stderr == b"use litecompute probe [--numerics]\n"

    for _ in range(2):
        check = invoke("--numerics")
        assert check.returncode == 0 and check.stdout == expected and not check.stderr
    print("Two isolated calculation checks, four input refusals and scratch cleanup passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-install-") as trial:
        exercise(Path(sys.argv[1]).resolve(strict=True), Path(trial))
