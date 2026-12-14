"""Compare the files in two local LiteCompute images without executing either image."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import re
import secrets
import subprocess
import sys
import tarfile
import zlib
from pathlib import PurePosixPath

# A newly created, never started container can include empty mount points.
generated = {".dockerenv", "dev/console", "etc/hosts", "etc/resolv.conf", "etc/hostname"}
required = {
    "app/litecompute",
    "app/runtime.lock.json",
    "app/python/bin/python3.13",
    "app/workers/guard.py",
    "app/licenses/Go/LICENSE",
    "app/licenses/system/versions",
    "etc/passwd",
    "etc/group",
    "etc/ssl/certs/ca-certificates.crt",
}


def inspect(source):
    entries = {}
    total = 0
    with tarfile.open(fileobj=source, mode="r|") as archive:
        for item in archive:
            name = item.name
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or str(path) != name or name in entries:
                raise ValueError("Unexpected or duplicate image path")
            if len(entries) >= 30000 or item.size < 0 or item.size > 128 << 20:
                raise ValueError("Unexpected image member size")
            total += item.size
            if total > 550 << 20:
                raise ValueError("Unexpected installation size")
            if name in generated:
                if not item.isfile() or item.size:
                    raise ValueError("Unexpected container mount")
                content = ""
            elif name == "etc/mtab":
                if not item.issym() or item.linkname != "/proc/mounts":
                    raise ValueError("Unexpected container link")
                content = item.linkname
            elif item.isfile():
                if not (name.startswith(("app/", "lib/", "lib64/")) or name in required) or name.endswith(
                    (".tar", ".tar.gz", ".whl")
                ):
                    raise ValueError("Unexpected runtime file")
                with archive.extractfile(item) as file:
                    content = hashlib.file_digest(file, "sha256").hexdigest()
            elif item.issym():
                if (
                    not name.startswith("app/python/")
                    or "/" in item.linkname
                    or item.linkname in {"", ".", ".."}
                ):
                    raise ValueError("Unexpected runtime link")
                content = item.linkname
            elif item.isdir():
                content = ""
            else:
                raise ValueError("Unexpected runtime entry")
            entries[name] = (item.type.decode(), item.mode, item.uid, item.gid, item.size, content)
    if not required.issubset(entries) or any(entries[key][0] != "0" for key in required):
        raise ValueError("Missing image contents")
    return entries


def stream(cmd, read):
    with subprocess.Popen(["docker", *cmd], stdout=subprocess.PIPE) as proc:
        try:
            result = read(proc.stdout)
            # Some exporters append zero padding after the tar end marker.
            while proc.stdout.read(1 << 16):
                pass
            if proc.wait(timeout=60):
                raise ValueError("Image export failed")
        except BaseException:
            proc.kill()
            raise
    return result


def size(source):
    # Compress the local image export, including configuration and all layers.
    encoder = zlib.compressobj(level=6, wbits=31)
    total = consumed = 0
    while block := source.read(1 << 20):
        consumed += len(block)
        total += len(encoder.compress(block))
    total += len(encoder.flush())
    if not consumed or not 0 < total <= 300 << 20:
        raise ValueError("Unexpected compressed image size")
    return total


def inventory(image):
    if not re.fullmatch(r"lite-compute-dev:[a-z0-9-]{1,80}", image):
        raise ValueError("Expected a local test image")
    name = "lite-compute-dev-verify-" + secrets.token_hex(6)
    options = ["--pull=never", "--network=none", "--read-only", "--cap-drop=ALL", "--name", name]
    cid = subprocess.check_output(["docker", "create", *options, image, "probe"], text=True).strip()
    if not re.fullmatch("[a-f0-9]{64}", cid):
        raise ValueError("Unexpected container identity")
    try:
        entries = stream(["export", cid], inspect)
    finally:
        subprocess.run(["docker", "rm", cid], capture_output=True, check=True)
    data = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()
    print(
        json.dumps(
            dict(
                entries=len(entries),
                installedBytes=sum(value[4] for value in entries.values()),
                executable=entries["app/litecompute"][-1],
                inventory=hashlib.sha256(data).hexdigest(),
                compressedSaveBytes=stream(["image", "save", image], size),
            ),
            sort_keys=True,
        ),
        flush=True,
    )
    return entries


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] == sys.argv[2]:
        sys.exit("Supply the two project image tags")
    if inventory(sys.argv[1]) != inventory(sys.argv[2]):
        sys.exit("Installed container files differ")
    print("The two installed runtime trees match")
