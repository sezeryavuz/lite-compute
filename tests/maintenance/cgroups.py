"""Exercise the only accepted source for the numerical worker's limit files."""

# SPDX-License-Identifier: Apache-2.0
import inspect
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "workers"))
from guard import process_limits, restrict

# Check the confinement call on every platform, including jobs where
# entering Linux isolation is not possible.
parameters = ([], False, 512 << 20)
inspect.signature(restrict).bind(*parameters)
for path in ["", "build.slice/worker-13.scope", "ci/a:b", "jobs/7"]:
    paths = process_limits(f"0::/{path}\n".encode())
    assert paths == tuple(str(Path("/sys/fs/cgroup") / path / file) for file in ("cpu.max", "memory.max"))
for bad in (
    b"0::",
    b"0:://etc\n",
    b"0::/../etc\n",
    b"0::/a//b\n",
    b"0::/./x\n",
    b"1:cpu:/a\n",
    b"0::/a\n0::/b\n",
    b"0::/a\0b\n",
    b"0::/non-ascii\xff\n",
    b"0::/no-newline",
    b"0::/user\nextra",
    b"0::/" + b"x" * 4096 + b"\n",
):
    try:
        process_limits(bad)
    except (RuntimeError, UnicodeError):
        continue
    raise AssertionError("invalid cgroup path")
print("Root and nested unified cgroups accepted, 12 invalid memberships refused")

if sys.argv[1:] == ["--worker"]:
    assert sys.platform == "linux"
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-probe-") as tmp:
        # Use a child so the parent can remove the scratch directory after confinement.
        pid = os.fork()
        if pid == 0:
            try:
                os.chdir(tmp)
                controls = list(map(Path, process_limits(Path("/proc/self/cgroup").read_bytes())))
                folder = controls[0].parent
                existing = [path for path in controls if path.is_file()]
                forbidden = [
                    folder / item for item in ("cpu.stat", "cgroup.procs") if (folder / item).is_file()
                ]
                assert forbidden
                restrict(*parameters)
                for path in existing:
                    assert path.read_bytes()
                for path in [folder, *forbidden]:
                    try:
                        os.close(os.open(path, os.O_RDONLY))
                    except PermissionError:
                        continue
                    raise AssertionError("unexpected cgroup access")
            except BaseException:
                os._exit(1)
            os._exit(0)
        assert os.waitpid(pid, 0) == (pid, 0), "cgroup isolation check failed"
    print("Own limit reads and sibling control denials passed")
