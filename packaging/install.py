"""Build a private, relocatable installation without global package changes."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

from attribution import exact_tree
from runtime import fetch, timing, tree

root = Path(__file__).resolve().parents[1]
build = root / "build"
packaging = root / "packaging"
config = json.loads((packaging / "toolchain.json").read_text())


def run(*cmd):
    subprocess.run(cmd, cwd=root, check=True)


def check_compiler(folder, archive):
    # Check the entire distribution, including the linker, bundled build
    # tools and standard library, before executing even "go env".
    files, programs = {}, set()
    with tarfile.open(archive, "r|gz") as source:
        for member in source:
            if member.isdir():
                continue
            if not member.isfile() or member.name in files:
                raise ValueError("Unexpected toolchain member")
            with source.extractfile(member) as content:
                files[member.name] = hashlib.file_digest(content, "sha256").hexdigest()
            if member.mode & stat.S_IXUSR:
                programs.add(member.name)
    if "go/bin/go" not in programs:
        raise ValueError("Missing toolchain executable")
    exact_tree(folder, files)
    for name in files:
        mode = (folder / name).stat().st_mode
        if bool(mode & stat.S_IXUSR) != (name in programs) or mode & (stat.S_ISUID | stat.S_ISGID):
            raise ValueError("Unexpected toolchain file mode")


def prepare_compiler(location, archive, url, expected):
    # Never repair the old directory in place. A failed or interrupted
    # unpack must not leave a partially populated installation at location.
    if location.is_symlink() or location.parent.is_symlink():
        raise ValueError("Unexpected toolchain link")
    fetch(archive, url, expected)
    start = time.monotonic_ns()
    if location.exists():
        check_compiler(location, archive)
    else:
        location.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=location.parent, prefix="compiler-") as work:
            folder = Path(work) / "distribution"
            folder.mkdir()
            run("tar", "-xzf", archive, "-C", folder)
            check_compiler(folder, archive)
            if location.is_symlink() or location.exists():
                raise ValueError("Toolchain location changed")
            folder.rename(location)
    timing("compiler", start)


def configure(target):
    go = config["version"]
    archive = go + "." + target + ".tar.gz"
    if build.is_symlink():
        sys.exit("Unexpected link at build root")
    cache = Path(os.getenv("LC_DOWNLOADS", build / "downloads"))
    cache.mkdir(exist_ok=True, parents=True)
    # Go package wildcards ignore underscore-prefixed directories.
    location = build / "_tools" / go
    os.environ.update(
        GOWORK="off",
        GOTOOLCHAIN="local",
        GOENV="off",
        GOFLAGS="-mod=readonly",
        GOCACHE=str(build / "cache/go"),
        GOPATH=str(build / "_modules"),
        GOPROXY="off" if os.getenv("LC_OFFLINE") else "https://proxy.golang.org",
        GOSUMDB="sum.golang.org",
        GOPRIVATE="",
        GONOPROXY="",
        GONOSUMDB="",
        PYTHONDONTWRITEBYTECODE="1",
        PYTHON=sys.executable,
    )
    try:
        prepare_compiler(location, cache / archive, "https://go.dev/dl/" + archive, config[target])
    except (OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError):
        sys.exit("Unverified Go installation. Preserve this build and use a clean checkout.")
    os.environ["GOROOT"] = str(location / "go")
    os.environ["GO"] = "go"
    os.environ["PATH"] = str(location / "go/bin") + os.pathsep + os.environ["PATH"]
    if subprocess.check_output(["go", "env", "GOVERSION"], cwd=root).decode().strip() != go:
        sys.exit("Incorrect toolchain")
    start = time.monotonic_ns()
    run("go", "mod", "download")
    timing("modules", start)
    run("go", "mod", "verify")


def check_numerics(executable):
    # A previous command line accepted unknown options silently. Require
    # evidence the calculation ran, even after the process exits normally.
    start = time.monotonic_ns()
    expected = b"Synthetic Welch check passed. Seven observations gave B minus A = 2 mg/L and df = 5.\n"
    try:
        result = subprocess.run(
            [executable, "probe", "--numerics"],
            cwd=root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=300,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        sys.exit("Installation check unavailable. Check permissions and temporary storage.")
    if result.returncode or result.stderr or result.stdout != expected:
        sys.exit(
            "Installation check failed. Stop and inspect the build with litecompute probe --numerics."
        )
    timing("probe", start)
    print(result.stdout.decode("ascii"), end="")


def main():
    start = time.monotonic_ns()
    machine = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
    target = sys.platform + "-" + machine.get(platform.machine(), "unknown")
    if target not in config:
        sys.exit("No verified runtime for this target.")
    if not shutil.which("make") or not shutil.which("tar"):
        sys.exit("Install make and tar before building.")
    configure(target)
    dest = build / target
    if (dest / "python").exists():
        expected = json.loads((packaging / "runtime.tree.json").read_text())
        if tree(dest / "python") != expected[target]:
            sys.exit("Unexpected runtime tree. Preserve this build and use a clean checkout.")
    run("make", "build", "runtime", "notices")
    check_numerics(dest / "litecompute")
    timing("installation", start)
    print("Verified local build:", target)
    print("Start a new library with", f"build/{target}/litecompute serve --init --data data")


if __name__ == "__main__":
    main()
