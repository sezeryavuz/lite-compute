"""Build deterministic unsigned candidate artifacts from a reviewed source tree."""

# SPDX-License-Identifier: Apache-2.0
import contextlib
import datetime
import gzip
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

from attribution import exact_tree, inventory, regular_digest, verify_go, verify_wheels
from runtime import sha, tree


def canonical(x):
    return (json.dumps(x, sort_keys=True, indent=2, ensure_ascii=True) + "\n").encode()


def output(*cmd):
    return subprocess.check_output(cmd).decode().strip()


def verify_inputs(root, target):
    for directory in (root.parent, root):
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError("Expected physical build directory")
    if regular_digest(root / "runtime.lock.json") != regular_digest(Path("packaging/runtime.lock.json")):
        raise ValueError("Installed dependency lock changed")
    files = output("git", "ls-files", "-z", "--", "workers/*.py").rstrip("\0").split("\0")
    if not files or any(Path(f).parent != Path("workers") for f in files):
        raise ValueError("Unexpected worker inventory")
    exact_tree(root / "workers", {Path(f).name: regular_digest(Path(f)) for f in files})
    verify_go(root, target)
    if tree(root / "python") != json.loads(Path("packaging/runtime.tree.json").read_text())[target]:
        raise ValueError("Installed runtime changed")
    verify_wheels(root, target)
    return regular_digest(root / "litecompute")


def main(target, rev):
    if target not in inventory["wheels"]:
        sys.exit("Unrecognized build target")
    if not re.fullmatch("[0-9a-f]{40}", rev) or rev != output("git", "rev-parse", "HEAD"):
        sys.exit("Use the exact checked out commit")
    if output("git", "status", "--porcelain", "--untracked-files=normal"):
        sys.exit("Create release evidence from a clean checkout")
    root = Path("build") / target
    binary_hash = verify_inputs(root, target)
    destination = Path("dist") / rev / target
    with output_directory(destination) as staging:
        counts = assemble(root, target, rev, binary_hash, staging)
        if verify_inputs(root, target) != binary_hash:
            raise ValueError("Binary changed during assembly")
    print(destination, counts)


@contextlib.contextmanager
def output_directory(destination):
    for directory in (destination.parent.parent, destination.parent):
        if directory.is_symlink():
            sys.exit("Unexpected link in output path")
        directory.mkdir(exist_ok=True)
    # Discard incomplete assemblies. A previous set may be compared,
    # never overwritten or extended with stale files.
    with tempfile.TemporaryDirectory(prefix=".lite-compute-dev-", dir=destination.parent) as work:
        staging = Path(work) / destination.name
        staging.mkdir()
        yield staging
        if destination.exists() or destination.is_symlink():
            exact_tree(destination, {p.name: regular_digest(p) for p in staging.iterdir()})
        else:
            staging.rename(destination)


def assemble(root, target, rev, binary_hash, dist):
    epoch = int(output("git", "show", "-s", "--format=%ct", rev))
    stamp = datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    binary = root / "litecompute"
    info = json.loads(output("go", "version", "-m", "-json", binary))
    build_id = output("go", "tool", "buildid", binary)
    settings = {s["Key"]: s["Value"] for s in info["Settings"]}
    toolchain = json.loads(Path("packaging/toolchain.json").read_text())
    if (
        build_id != target + "-" + rev
        or info["Path"] != "github.com/sezeryavuz/lite-compute/cmd/litecompute"
        or info["GoVersion"] != toolchain["version"]
        or target not in toolchain
        or settings["GOOS"] + "-" + settings["GOARCH"] != target
        or settings.get("CGO_ENABLED") != ("1" if target == "darwin-arm64" else "0")
        or settings.get("-trimpath") != "true"
    ):
        sys.exit("Unexpected binary identity, target or build settings")
    runtime = json.loads(Path("packaging/runtime.lock.json").read_text())[target]
    sbom = dict(
        spdxVersion="SPDX-2.3",
        dataLicense="CC0-1.0",
        SPDXID="SPDXRef-DOCUMENT",
        name="LiteCompute-" + target,
        documentNamespace="https://github.com/sezeryavuz/lite-compute/spdx/" + rev + "/" + target,
        creationInfo=dict(created=stamp, creators=["Tool: LiteCompute packaging"]),
        packages=[],
        relationships=[],
    )

    def package(name, version, url, checksum=None, declared="NOASSERTION"):
        key = "SPDXRef-Package-" + str(len(sbom["packages"]))
        p = dict(
            name=name,
            SPDXID=key,
            versionInfo=version,
            downloadLocation=url,
            filesAnalyzed=False,
            licenseConcluded="NOASSERTION",
            licenseDeclared=declared,
            copyrightText="NOASSERTION",
        )
        if checksum:
            p["checksums"] = [dict(algorithm="SHA256", checksumValue=checksum)]
        sbom["packages"].append(p)
        sbom["relationships"].append(
            dict(
                spdxElementId="SPDXRef-Package-0" if len(sbom["packages"]) > 1 else "SPDXRef-DOCUMENT",
                relationshipType="DEPENDS_ON" if len(sbom["packages"]) > 1 else "DESCRIBES",
                relatedSpdxElement=key,
            )
        )
        return p

    package(
        "LiteCompute",
        rev,
        "https://github.com/sezeryavuz/lite-compute/tree/" + rev,
        binary_hash,
        "Apache-2.0",
    )
    package("Go", info["GoVersion"], "https://go.dev/dl/", declared="BSD-3-Clause")
    for dep in info["Deps"]:
        if not (root / "licenses" / (dep["Path"] + "@" + dep["Version"]) / "LICENSE").exists():
            sys.exit("Missing Go module attribution")
        package(
            dep["Path"],
            dep["Version"],
            "https://pkg.go.dev/" + dep["Path"] + "@" + dep["Version"],
            declared=inventory["modules"][dep["Path"] + "@" + dep["Version"]]["declared"],
        )["comment"] = "Go module checksum " + dep["Sum"]
    for checksum, url in runtime:
        name, ver, *_ = url.split("/")[-1].replace("%2B", "+").split("-")
        declared = {
            "duckdb": "MIT",
            "numpy": "BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0",
            "scipy": "BSD-3-Clause",
        }.get(name, "NOASSERTION")
        package(name, ver, url, checksum, declared)["comment"] = (
            "See installed notices for bundled components and additional terms."
        )
    sbom_path = dist / "sbom.spdx.json"
    sbom_path.write_bytes(canonical(sbom))
    archive = dist / ("litecompute-" + target + ".tar.gz")
    paths = []
    for name in [
        "litecompute",
        "workers",
        "python",
        "licenses",
        "runtime.lock.json",
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY.md",
    ]:
        source = root / name
        if not source.exists():
            sys.exit("Incomplete distribution")
        paths.append(source)
        if source.is_dir():
            paths.extend(sorted(source.rglob("*")))
    # Never archive the build root itself. Names, modes, owners and timestamp
    # are identical for the same source revision and inputs.
    total = 0
    with (
        archive.open("wb") as stream,
        gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0, compresslevel=7) as gz,
    ):
        with tarfile.open(mode="w|", fileobj=gz, format=tarfile.PAX_FORMAT, dereference=False) as tar:
            for path in paths:
                name = path.relative_to(root).as_posix()
                if name.startswith("workers/") and (not name.endswith(".py") or "/" in name[8:]):
                    sys.exit("Unexpected worker file")
                meta = tar.gettarinfo(str(path), "litecompute/" + name)
                meta.uid = meta.gid = 0
                meta.uname = meta.gname = ""
                meta.mtime = epoch
                meta.pax_headers.clear()
                if meta.issym():
                    if not name.startswith("python/") or "/" in meta.linkname:
                        sys.exit("Unexpected symlink")
                    meta.mode = 0o777
                    tar.addfile(meta)
                elif meta.isdir():
                    meta.mode = 0o755
                    tar.addfile(meta)
                elif meta.isfile():
                    meta.mode = 0o755 if name in {"litecompute", "python/bin/python3.13"} else 0o644
                    total += meta.size
                    with path.open("rb") as f:
                        tar.addfile(meta, f)
                else:
                    sys.exit("Unexpected archive member")
    if total > 550 * 2**20 or archive.stat().st_size > 180 * 2**20:
        sys.exit("Package exceeds the installation budget")
    provenance = {
        "status": "unsigned local candidate",
        "source": "https://github.com/sezeryavuz/lite-compute",
        "revision": rev,
        "target": target,
        "go": info["GoVersion"],
        "buildID": build_id,
        "commitTime": stamp,
        "command": "make bundle",
        "inputs": {
            name: sha(Path(name))
            for name in [
                "Makefile",
                "packaging/bundle.py",
                "packaging/install.py",
                "packaging/go-notices.sh",
                "packaging/notices.py",
                "go.mod",
                "go.sum",
                "packaging/runtime.lock.json",
                "packaging/sqlite-darwin-arm64.txt",
                "packaging/sqlite-linux.txt",
                "packaging/runtime.tree.json",
                "packaging/toolchain.json",
                "packaging/runtime.py",
                "packaging/licenses.json",
                "packaging/attribution.py",
                "Dockerfile",
            ]
        },
        "materials": [{"uri": url, "sha256": checksum} for checksum, url in runtime],
        "subjects": {p.name: sha(p) for p in [binary, archive, sbom_path]},
        "bytes": {"installed": total, "archive": archive.stat().st_size},
    }
    report = dist / "provenance.json"
    report.write_bytes(canonical(provenance))
    (dist / "SHA256SUMS").write_text(
        "".join(f"{sha(p)}  {p.name}\n" for p in [archive, sbom_path, report])
    )
    return provenance["bytes"]


if __name__ == "__main__":
    main(*sys.argv[1:])
