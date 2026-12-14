"""Prepare the two exact, untracked input files for a disconnected Docker build."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import io
import json
import os
import re
import stat
import tarfile
import tempfile
from pathlib import Path

from attribution import inventory, regular_digest
from runtime import fetch

root = Path(__file__).resolve().parents[1]
targets = ("linux-amd64", "linux-arm64")
names = ("modules", *targets)
notices = "python-notices-20261211.tar.gz"


def folder(path):
    if path.resolve() != path or not path.is_dir():
        raise ValueError("Expected a physical directory")
    return path


def single(path, maximum):
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or path.resolve() != path
        or info.st_nlink != 1
        or not 0 < info.st_size <= maximum
    ):
        raise ValueError("Unexpected build input")
    return info.st_size


def locks(directory):
    pins = {}
    allowed = {"unpack.sh"}
    single(directory / "unpack.sh", 4096)
    for name in names:
        key = name + ".sha256"
        single(directory / key, 128)
        pin = (directory / key).read_text()
        if not re.fullmatch(r"[a-f0-9]{64}  " + name + r"\.tar\n", pin):
            raise ValueError("Unexpected input lock")
        pins[name] = pin[:64]
        allowed.update({key, name + ".tar"})
    if {p.name for p in directory.iterdir()} - allowed:
        raise ValueError("Unexpected offline directory entry")
    return pins


def verify(file, pin):
    single(file, 160 << 20)
    if regular_digest(file) != pin:
        raise ValueError("Build inputs differ from the reviewed files")


def modules(build):
    cache = folder(build / "_modules/pkg/mod/cache/download")
    inputs = {}
    for key in inventory["modules"]:
        path, version = key.split("@")
        if (
            not re.fullmatch(r"[a-z0-9][a-z0-9./-]*", path)
            or any(part in ("", ".", "..") for part in path.split("/"))
            or not re.fullmatch(r"v[0-9a-z.-]+", version)
        ):
            raise ValueError("Unexpected module coordinate")
        prefix = f"{path}/@v/{version}"
        for suffix in (".mod", ".zip", ".info"):
            name = prefix + suffix
            source = cache / name
            if suffix != ".info":
                inputs[name] = source
                continue
            # Only fields required by the local file proxy are carried over.
            single(source, 4096)
            info = json.loads(source.read_bytes())
            if info["Version"] != version or not re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", info["Time"]
            ):
                raise ValueError("Unexpected module version or date")
            metadata = {"Time": info["Time"], "Version": version}
            inputs[name] = (json.dumps(metadata, separators=(",", ":")) + "\n").encode()
    return inputs


def runtime(build, target, acquire):
    cache = folder(build / "downloads")
    sources = json.loads((root / "packaging/runtime.lock.json").read_text())[target]
    inputs = {notices: cache / notices}
    for pin, url in sources:
        name = url.rsplit("/", 1)[-1]
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9%_.+-]+", name) or name in inputs:
            raise ValueError("Unexpected archive name")
        source = cache / name
        if acquire:
            fetch(source, url, pin)
        inputs[name] = source
    return inputs


def assemble(dest, inputs, expected):
    total = 0
    with tarfile.open(dest, "x:", format=tarfile.USTAR_FORMAT) as archive:
        for name, source in sorted(inputs.items()):
            member = tarfile.TarInfo(name)
            literal = isinstance(source, bytes)
            member.size = len(source) if literal else single(source, 64 << 20)
            total += member.size
            if total > 150 << 20:
                raise ValueError("Unexpected total input size")
            with io.BytesIO(source) if literal else source.open("rb") as stream:
                archive.addfile(member, stream)
    verify(dest, expected)


def prepare(base, target, mode):
    if target not in targets or mode not in ("cache", "acquire", "check"):
        raise ValueError("Unsupported build or acquisition mode")
    directory = folder(base / "offline")
    pins = locks(directory)
    missing = {}
    for name in names:
        archive = directory / (name + ".tar")
        if archive.is_symlink() or archive.exists():
            verify(archive, pins[name])
        elif name in ("modules", target):
            missing[name] = archive
    if mode == "check" and missing:
        raise ValueError("Prepare the missing build inputs before going offline")
    if missing:
        build = folder(base / "build")
        with tempfile.TemporaryDirectory(prefix="acquire-", dir=build) as temp:
            for name, archive in missing.items():
                sources = (
                    modules(build) if name == "modules" else runtime(build, target, mode == "acquire")
                )
                assemble(Path(temp) / archive.name, sources, pins[name])
            for archive in missing.values():
                # A concurrent existing file must never be replaced.
                source = Path(temp) / archive.name
                os.link(source, archive)
                source.unlink()
    for name in ("modules", target):
        verify(directory / (name + ".tar"), pins[name])
        print("Verified", name, pins[name])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=targets)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="verify existing inputs only")
    mode.add_argument("--acquire", action="store_true", help="allow missing locked runtime downloads")
    args = parser.parse_args()
    try:
        prepare(root, args.target, "check" if args.check else "acquire" if args.acquire else "cache")
    except (ValueError, KeyError, TypeError, OSError, tarfile.TarError):
        raise SystemExit(
            "Cannot verify offline inputs. Preserve existing files and review the build caches."
        ) from None
