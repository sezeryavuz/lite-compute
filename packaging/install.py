"""Build a private, relocatable installation without global package changes."""

# SPDX-License-Identifier: Apache-2.0
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from runtime import fetch, tree

root = Path(__file__).resolve().parents[1]
build = root / "build"
packaging = root / "packaging"
config = json.loads((packaging / "toolchain.json").read_text())


def run(*cmd):
    subprocess.run(cmd, cwd=root, check=True)


def configure(target):
    go = config["version"]
    archive = go + "." + target + ".tar.gz"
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
    if not (location / "go/bin/go").is_file():
        fetch(cache / archive, "https://go.dev/dl/" + archive, config[target])
        location.mkdir(exist_ok=True, parents=True)
        run("tar", "-xzf", cache / archive, "-C", location)
    os.environ["PATH"] = str(location / "go/bin") + os.pathsep + os.environ["PATH"]
    if subprocess.check_output(["go", "env", "GOVERSION"], cwd=root).decode().strip() != go:
        sys.exit("Incorrect toolchain")
    run("go", "mod", "download")
    run("go", "mod", "verify")


def main():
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
    run(dest / "litecompute", "probe")
    print("Verified local build:", target)
    print("Start a new library with", f"build/{target}/litecompute serve --init --data data")


if __name__ == "__main__":
    main()
