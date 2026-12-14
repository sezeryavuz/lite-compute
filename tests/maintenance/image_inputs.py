"""Exercise the image comparison on inert, in-memory tar streams."""

# SPDX-License-Identifier: Apache-2.0
import io
import sys
import tarfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from image_tree import inspect, inventory, required, size


def refused(function):
    try:
        function()
    except ValueError:
        return
    raise AssertionError("Unverified image accepted")


def read(extra=(), omit="", edit=None):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w|") as sink:
        for path in sorted(required):
            if path == omit:
                continue
            item = tarfile.TarInfo(path)
            payload = path.encode()
            if path == "app/litecompute" and edit:
                payload = edit(item, payload)
            item.size = len(payload)
            sink.addfile(item, io.BytesIO(payload))
        for item in extra:
            sink.addfile(item, io.BytesIO(b"X" * item.size))
    data.seek(0)
    return inspect(data)


def attr(name, value):
    def set_field(item, payload):
        setattr(item, name, value)
        return payload

    return set_field


def link(name, dest):
    item = tarfile.TarInfo(name)
    item.type = tarfile.SYMTYPE
    item.linkname = dest
    return item


def main():
    baseline = read()
    for name, val in [("mode", 0o711), ("gid", 20), ("uid", 17)]:
        assert read(edit=attr(name, val)) != baseline
    assert read(edit=attr("mtime", 123)) == baseline
    assert read(edit=lambda _, data: data[::-1]) != baseline
    for name in required:
        refused(lambda: read(omit=name))
    script = link("app/python/bin/python3", "python3.13")
    valid = [script, link("etc/mtab", "/proc/mounts"), tarfile.TarInfo("dev/console")]
    assert len(read(extra=valid)) == len(baseline) + len(valid)
    for name in (
        "app/litecompute",
        "bin/sh",
        "app/archive.tar",
        "app/artifact.whl",
        "/app/x",
        "app/../x",
    ):
        refused(lambda: read(extra=[tarfile.TarInfo(name)]))
    pipe = tarfile.TarInfo("app/sample")
    pipe.type = tarfile.FIFOTYPE
    marker = tarfile.TarInfo("etc/hostname")
    marker.size = 1
    for member in [
        pipe,
        marker,
        link("etc/mtab", "/other"),
        link("app/python/p", ".."),
        link("app/python/p", "../x"),
        link("app/other", "python3.13"),
    ]:
        refused(lambda: read(extra=[member]))
    for image in ("remote:tag", "lite-compute-dev:../unknown", "--help"):
        refused(lambda: inventory(image))
    refused(lambda: size(io.BytesIO()))
    assert size(io.BytesIO(b"A" * 4096)) < 4096
    print("Image file, mode, ownership and link checks passed")


if __name__ == "__main__":
    main()
