"""Check one unsigned LiteCompute candidate offline. No extraction or execution."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import stat
import sys
import tarfile
import zlib
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/sezeryavuz/lite-compute"
MIB = 1 << 20
TARGETS = ("darwin-arm64", "linux-amd64", "linux-arm64")
BUILD_INPUTS = (
    "Dockerfile",
    "Makefile",
    "go.mod",
    "go.sum",
    "packaging/attribution.py",
    "packaging/bundle.py",
    "packaging/go-notices.sh",
    "packaging/install.py",
    "packaging/licenses.json",
    "packaging/notices.py",
    "packaging/runtime.lock.json",
    "packaging/runtime.py",
    "packaging/runtime.tree.json",
    "packaging/sqlite-darwin-arm64.txt",
    "packaging/sqlite-linux.txt",
    "packaging/toolchain.json",
)


class Invalid(ValueError):
    """A fixed public reason. Never quote paths or submitted values."""


def require(ok, reason):
    if not ok:
        raise Invalid(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def source(name):
    return (ROOT / name).read_bytes()


def locked(name):
    return json.loads(source("packaging/" + name + ".json"))


def canonical(data):
    return (json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


@contextmanager
def member(directory, name, maximum):
    # Names are constants or come from an allowlisted target, never the listing.
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(fd)
        require(
            stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 < before.st_size <= maximum,
            "Expected one bounded regular file",
        )
        yield stream
        after = os.fstat(fd)
        require(
            (before.st_size, before.st_ctime_ns) == (after.st_size, after.st_ctime_ns),
            "File changed during verification",
        )


def listing(raw, index_digest, names):
    require(digest(raw) == index_digest, "Check the independently retained index digest")
    entries = raw.splitlines(keepends=True)
    require(len(entries) == len(names), "Unexpected checksum count")
    out = {}
    for name, line in zip(names, entries, strict=True):
        require(
            re.fullmatch(rb"[0-9a-f]{64}", line[:64]) and line[64:] == b"  " + name.encode() + b"\n",
            "Unexpected checksum entry",
        )
        out[name] = line[:64].decode()
    return out


def modules(licenses, target):
    expected = set(licenses["modules"])
    if target.startswith("linux-"):
        expected -= {"github.com/mattn/go-isatty@v0.0.24", "github.com/ncruces/go-strftime@v1.1.0"}
    return expected


def check_sbom(raw, target, revision, stamp, binary):
    """Enforce this project's package-level SPDX profile, including every edge."""
    data = json.loads(raw)
    require(canonical(data) == raw, "Inventory encoding changed")
    packages = data.pop("packages")
    edges = data.pop("relationships")
    require(
        data
        == dict(
            spdxVersion="SPDX-2.3",
            dataLicense="CC0-1.0",
            SPDXID="SPDXRef-DOCUMENT",
            name="LiteCompute-" + target,
            documentNamespace=f"{REPO}/spdx/{revision}/{target}",
            creationInfo=dict(created=stamp, creators=["Tool: LiteCompute packaging"]),
        ),
        "Wrong inventory identity",
    )
    toolchain = locked("toolchain")
    licenses = locked("licenses")
    expected = {
        "LiteCompute": (revision, REPO + "/tree/" + revision, "Apache-2.0", binary, None),
        "Go": (toolchain["version"], "https://go.dev/dl/", "BSD-3-Clause", None, None),
    }
    sums = {
        (name, version): checksum
        for name, version, checksum in (line.split() for line in source("go.sum").decode().splitlines())
    }
    for module in modules(licenses, target):
        name, version = module.rsplit("@", 1)
        expected[name] = (
            version,
            "https://pkg.go.dev/" + module,
            licenses["modules"][module]["declared"],
            None,
            "Go module checksum " + sums[(name, version)],
        )
    claims = {
        "cpython": "NOASSERTION",
        "duckdb": "MIT",
        "scipy": "BSD-3-Clause",
        "numpy": "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0",
    }
    for checksum, url in locked("runtime.lock")[target]:
        name, version, *_ = url.rsplit("/", 1)[1].replace("%2B", "+").split("-")
        expected[name] = (
            version,
            url,
            claims[name],
            checksum,
            "See installed notices for bundled components and additional terms.",
        )
    require(len(expected) == len(packages) == len(edges), "Incomplete inventory")
    for i, (item, edge) in enumerate(zip(packages, edges, strict=True)):
        name = item.pop("name")
        require(name in expected and (i != 0 or name == "LiteCompute"), "Duplicate or unexpected package")
        version, url, license_id, checksum, comment = expected.pop(name)
        key = f"SPDXRef-Package-{i}"
        if checksum:
            require(
                item.pop("checksums") == [dict(algorithm="SHA256", checksumValue=checksum)],
                "Wrong inventory checksum",
            )
        if comment:
            require(item.pop("comment") == comment, "Wrong attribution reference")
        require(
            item.pop("filesAnalyzed") is False
            and item
            == dict(
                SPDXID=key,
                versionInfo=version,
                downloadLocation=url,
                licenseDeclared=license_id,
                licenseConcluded="NOASSERTION",
                copyrightText="NOASSERTION",
            ),
            "Wrong package declaration",
        )
        require(
            edge
            == dict(
                spdxElementId="SPDXRef-Package-0" if i else "SPDXRef-DOCUMENT",
                relationshipType="DEPENDS_ON" if i else "DESCRIBES",
                relatedSpdxElement=key,
            ),
            "Wrong dependency relationship",
        )
    return len(packages)


def check_provenance(raw, revision, target, hashes, archive, compressed):
    data = json.loads(raw)
    stamp = data["commitTime"]
    created = dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    require(created.strftime("%Y-%m-%dT%H:%M:%SZ") == stamp, "Unexpected build timestamp")
    binary = data["subjects"]["litecompute"]
    total = data["bytes"]["installed"]
    require(
        re.fullmatch("[a-f0-9]{64}", binary) and type(total) is int and 0 < total <= 550 * MIB,
        "Invalid executable digest or installed size",
    )
    expected = dict(
        status="unsigned local candidate",
        source=REPO,
        revision=revision,
        target=target,
        go=locked("toolchain")["version"],
        buildID=target + "-" + revision,
        commitTime=stamp,
        command="make bundle",
        inputs={name: digest(source(name)) for name in BUILD_INPUTS},
        materials=[dict(sha256=h, uri=u) for h, u in locked("runtime.lock")[target]],
        subjects={
            "litecompute": binary,
            archive: hashes[archive],
            "sbom.spdx.json": hashes["sbom.spdx.json"],
        },
        bytes=dict(installed=total, archive=compressed),
    )
    require(canonical(expected) == raw, "Provenance does not match the build or locked inputs")
    return stamp, int(created.timestamp()), binary, total


class Sequential:
    """Allow bounded reads and forward alignment over a single compressed tar."""

    def __init__(self, stream):
        self.stream = stream

    def tell(self):
        return self.stream.tell()

    def seek(self, offset):
        n = offset - self.tell()
        require(0 <= n < 512, "Unexpected archive offset")
        require(self.read(n) == bytes(n), "Invalid member padding")
        return self.tell()

    def read(self, n):
        require(0 <= n <= MIB and self.tell() + n <= 600 * MIB, "Unexpected archive expansion")
        return self.stream.read(n)


def check_header(item, epoch, names, dirs):
    raw = item.name
    require(
        raw.startswith("litecompute/")
        and len(raw) <= 512
        and raw.isascii()
        and raw.isprintable()
        and "\\" not in raw
        and ":" not in raw,
        "Unexpected member name",
    )
    name = raw[len("litecompute/") :]
    path = PurePosixPath(name)
    require(
        path.parts
        and path.as_posix() == name
        and not path.is_absolute()
        and ".." not in path.parts
        and name not in names
        and name not in dirs
        and str(path.parent) in dirs,
        "Unexpected member path or order",
    )
    require(
        item.uid == item.gid == 0
        and not item.uname
        and not item.gname
        and item.mtime == epoch
        and not (item.pax_headers.keys() - {"path"})
        and item.sparse is None,
        "Unexpected archive metadata",
    )
    if item.type == tarfile.DIRTYPE:
        require(item.mode == 0o755 and item.size == 0 and not item.linkname, "Unexpected directory")
    elif item.type == tarfile.SYMTYPE:
        link = item.linkname
        require(
            name.startswith("python/")
            and item.mode == 0o777
            and item.size == 0
            and re.fullmatch("[A-Za-z0-9_.+-]+", link)
            and link not in {".", ".."},
            "Unexpected link",
        )
    else:
        mode = 0o755 if name in ("litecompute", "python/bin/python3.13") else 0o644
        require(
            item.type == tarfile.REGTYPE
            and not item.linkname
            and 0 <= item.size <= 180 * MIB
            and item.mode == mode,
            "Unexpected regular file",
        )
    return name


def expected_files(target, binary):
    licenses = locked("licenses")
    wanted = modules(licenses, target)
    files = {"litecompute": binary}
    for name in ("LICENSE", "NOTICE", "THIRD_PARTY.md", "runtime.lock.json"):
        files[name] = digest(source("packaging/" + name if name == "runtime.lock.json" else name))
    for path in (ROOT / "workers").glob("*.py"):
        files["workers/" + path.name] = digest(path.read_bytes())
    for key in wanted:
        files[f"licenses/{key}/LICENSE"] = licenses["modules"][key]["sha256"]
    for path, h in licenses["additional"].items():
        if path.startswith(("Go/", "standalone/")) or path.rsplit("/", 1)[0] in wanted:
            files["licenses/" + path] = h
    return files


def check_files(entries, dirs, target, binary):
    parents = {str(p) for name in entries for p in PurePosixPath(name).parents}
    require(dirs == parents, "Incomplete or extra directories")
    runtime = hashlib.sha256()
    other = {}
    for name, record in sorted(entries.items()):
        if name.startswith("python/"):
            if record.startswith("L"):
                destination = PurePosixPath(name).with_name(record[1:]).as_posix()
                require(entries.get(destination, "").startswith("F"), "Unresolved runtime link")
            runtime.update((name[7:] + "\0" + record + "\n").encode())
        else:
            require(record.startswith("F"), "Unexpected application link")
            other[name] = record[1:]
    require(runtime.hexdigest() == locked("runtime.tree")[target], "Runtime tree mismatch")
    require(other == expected_files(target, binary), "Executable, workers, licenses or notices differ")


def check_archive(source_file, target, revision, epoch, binary, total):
    entries = {}
    dirs = {"."}
    installed = 0
    with gzip.GzipFile(fileobj=source_file, mode="rb") as raw:
        stream = Sequential(raw)
        with tarfile.open(mode="r:", fileobj=stream) as archive:
            for item in archive:
                require(len(entries) + len(dirs) < 30000, "Too many archive entries")
                name = check_header(item, epoch, entries, dirs)
                if item.isdir():
                    dirs.add(name)
                elif item.issym():
                    entries[name] = "L" + item.linkname
                else:
                    installed += item.size
                    require(installed <= total, "Archive exceeds claimed installation size")
                    h = hashlib.sha256()
                    with archive.extractfile(item) as data:
                        first = data.read(8192)
                        if name == "litecompute":
                            ids = re.findall(
                                rb'(?:Go\x00\x00|Go build ID: ")((?:linux|darwin)-(?:amd64|arm64)-[0-9a-f]{40})(?![0-9a-f])',
                                first,
                            )
                            require(
                                ids == [(target + "-" + revision).encode()],
                                "Unexpected executable build ID",
                            )
                        h.update(first)
                        for chunk in iter(lambda: data.read(256 * 1024), b""):
                            h.update(chunk)
                    entries[name] = "F" + h.hexdigest()
            # The writer terminates the final tar record with two empty blocks.
            end = archive.offset + 2 * tarfile.BLOCKSIZE
            tail = end + (-end) % tarfile.RECORDSIZE - stream.tell()
            require(
                512 <= tail <= 2 * tarfile.RECORDSIZE and stream.read(tail + 1) == bytes(tail),
                "Unexpected end of archive",
            )
    require(installed == total, "Installed byte count differs")
    check_files(entries, dirs, target, binary)
    return len(entries) + len(dirs) - 1


def verify(path, revision, target, index_digest):
    require(
        target in TARGETS
        and re.fullmatch("[0-9a-f]{40}", revision)
        and re.fullmatch("[0-9a-f]{64}", index_digest),
        "Invalid target, revision or index digest",
    )
    archive = f"litecompute-{target}.tar.gz"
    names = (archive, "sbom.spdx.json", "provenance.json")
    directory = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        with member(directory, "SHA256SUMS", 1024) as index:
            hashes = listing(index.read(1025), index_digest, names)
        require(set(os.listdir(directory)) == {"SHA256SUMS", *names}, "Unexpected candidate contents")
        reports = {}
        for name in names[1:]:
            with member(directory, name, MIB) as part:
                reports[name] = part.read(MIB + 1)
            require(digest(reports[name]) == hashes[name], "Metadata checksum mismatch")
        with member(directory, archive, 180 * MIB) as stream:
            compressed = os.fstat(stream.fileno()).st_size
            require(
                hashlib.file_digest(stream, "sha256").hexdigest() == hashes[archive],
                "Archive checksum mismatch",
            )
            stamp, epoch, binary, total = check_provenance(
                reports["provenance.json"], revision, target, hashes, archive, compressed
            )
            packages = check_sbom(reports["sbom.spdx.json"], target, revision, stamp, binary)
            stream.seek(0)
            entries = check_archive(stream, target, revision, epoch, binary, total)
    finally:
        os.close(directory)
    return dict(
        status="unsigned local candidate",
        revision=revision,
        target=target,
        indexSHA256=index_digest,
        packages=packages,
        entries=entries,
        installedBytes=total,
        archiveBytes=compressed,
        executableSHA256=binary,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("candidate", type=Path)
    cli.add_argument("--revision", required=True)
    cli.add_argument("--target", choices=TARGETS, required=True)
    cli.add_argument("--index-sha256", required=True, help="Independent SHA-256 digest of SHA256SUMS")
    args = cli.parse_args()
    try:
        result = verify(args.candidate, args.revision, args.target, args.index_sha256)
    except Invalid as exc:
        sys.exit(str(exc))
    except (
        ValueError,
        OSError,
        EOFError,
        tarfile.TarError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
        OverflowError,
        zlib.error,
    ):
        sys.exit("Malformed or unreadable candidate or verification inputs")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
