"""Verify build evidence as a reader, without installing the candidate."""

# SPDX-License-Identifier: Apache-2.0
import copy
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path("packaging").resolve()))
import verify_candidate as check

refusals = 0


@contextmanager
def refused(reason=None):
    global refusals
    try:
        yield
    except (check.Invalid, OSError, KeyError, ValueError) as e:
        if reason:
            assert isinstance(e, check.Invalid) and reason in str(e), e
        refusals += 1
        return
    raise AssertionError("Changed candidate passed")


def sha(value):
    return hashlib.sha256(value).hexdigest()


def encoded(data):
    return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()


def local_tree(path, revision, target, anchor):
    captured = {}

    def inspect(entries, dirs, where, binary):
        captured.update(files=entries, dirs=dirs, binary=binary)

    with patch.object(check, "check_files", side_effect=inspect):
        candidate = check.verify(path, revision, target, anchor)
    files, dirs, cpu = captured["files"], captured["dirs"], captured["binary"]
    assert (
        len(files) > 1000
        and candidate["packages"] >= 14
        and candidate["entries"] == len(dirs) + len(files) - 1
    )
    check.check_files(files, dirs, target, cpu)
    for name in [
        "litecompute",
        "python/lib/python3.13/uuid.py",
        "LICENSE",
        "NOTICE",
        "THIRD_PARTY.md",
        "licenses/Go/LICENSE",
        "runtime.lock.json",
        "workers/guard.py",
    ]:
        assert name in files
        with refused():
            check.check_files({**files, name: "F" + "0" * 64}, dirs, target, cpu)
    with refused("Unresolved runtime link"):
        check.check_files({**files, "python/bin/python3": "Lmissing"}, dirs, target, cpu)
    with refused("directories"):
        check.check_files(files, dirs | {"other"}, target, cpu)
    with refused():
        check.check_files({**files, "workers/extra.py": "F" + "1" * 64}, dirs, target, cpu)


def headers():
    for name, editable in [
        ("workers", dict(type=tarfile.DIRTYPE, mode=0o755)),
        ("python/bin/python", dict(type=tarfile.SYMTYPE, mode=0o777, linkname="python3.13")),
        ("workers/guard.py", dict(type=tarfile.REGTYPE, mode=0o644, size=15)),
    ]:
        item = tarfile.TarInfo("litecompute/" + name)
        for key, value in editable.items():
            setattr(item, key, value)
        parent = str(Path(name).parent)
        assert check.check_header(item, 0, {}, {parent}) == name
        for updates in (
            dict(uid=1),
            dict(mtime=1),
            dict(pax_headers={"comment": "x"}),
            dict(type=tarfile.LNKTYPE),
            dict(mode=item.mode | 0o4000),
            dict(name="unrelated"),
            dict(linkname="../other"),
            dict(name="litecompute/../file"),
            dict(name="litecompute/data//name"),
            dict(size=181 * 2**20),
        ):
            changed = copy.deepcopy(item)
            for key, value in updates.items():
                setattr(changed, key, value)
            with refused():
                check.check_header(changed, 0, {}, {parent})
        with refused():
            check.check_header(item, 0, {name: ""}, {parent})
    raw = check.Sequential(io.BytesIO(b"x"))
    with refused("padding"):
        raw.seek(1)
    with refused("expansion"):
        raw.read(2**20 + 1)
    with refused("offset"):
        raw.seek(-1)


def exercise(source, dest, revision, target):
    name = f"litecompute-{target}.tar.gz"
    archive = dest / name
    proof = dest / "provenance.json"
    sbom = dest / "sbom.spdx.json"
    manifest = dest / "SHA256SUMS"
    for path in (archive, proof, sbom, manifest):
        shutil.copyfile(source / path.name, path)
    good = manifest.read_bytes()
    anchor = sha(good)
    original_proof = json.loads(proof.read_bytes())
    original_sbom = json.loads(sbom.read_bytes())
    archive_hash = sha(archive.read_bytes())

    def verify(index):
        return check.verify(dest, revision, target, index)

    def repack(p=None, s=None):
        # Simulate a coherent replacement of the checksums as well as the
        # records. No candidate file acquires trust merely by matching itself.
        doc = copy.deepcopy(original_proof) if p is None else p
        sbom.write_bytes(encoded(original_sbom if s is None else s))
        doc["subjects"][sbom.name] = sha(sbom.read_bytes())
        proof.write_bytes(encoded(doc))
        values = (archive_hash, sha(sbom.read_bytes()), sha(proof.read_bytes()))
        content = "".join(
            f"{h}  {n}\n" for h, n in zip(values, (name, sbom.name, proof.name), strict=True)
        )
        manifest.write_bytes(content.encode())
        return sha(manifest.read_bytes())

    assert repack() == anchor
    with patch.object(check, "check_archive", side_effect=AssertionError("Reader opened the archive")):
        with refused("independently retained"):
            verify("0" * 64)
        for changed in (
            good[:-1],
            good + good,
            good.replace(name.encode(), b"other"),
            good.replace(b"  ", b" "),
        ):
            manifest.write_bytes(changed)
            with refused("checksum"):
                verify(sha(changed))
        manifest.write_bytes(good)
        proof.write_bytes(proof.read_bytes() + b" ")
        with refused("Metadata checksum"):
            verify(anchor)
        assert repack() == anchor
    local_tree(dest, revision, target, anchor)
    for change in (
        lambda p: p.update(status="signed"),
        lambda p: p.update(revision="b" * 40),
        lambda p: p.update(buildID="development"),
        lambda p: p.update(target="unknown"),
        lambda p: p["inputs"].pop("go.mod"),
        lambda p: p["materials"].pop(),
        lambda p: p["subjects"].update(litecompute="1" * 64),
        lambda p: p["bytes"].update(installed=True),
        lambda p: p["bytes"].update(archive=123),
        lambda p: p.update(extra=1),
    ):
        changed = copy.deepcopy(original_proof)
        change(changed)
        with refused():
            verify(repack(p=changed))
    for change in (
        lambda s: s.update(documentNamespace="unknown"),
        lambda s: s["creationInfo"].update(created="unrelated"),
        lambda s: s["packages"].pop(),
        lambda s: s["packages"][0].update(licenseDeclared="NOASSERTION"),
        lambda s: s["packages"][1].update(versionInfo="current"),
        lambda s: s["packages"][2].update(comment="unknown"),
        lambda s: s["packages"][-1]["checksums"][0].update(checksumValue="3" * 64),
        lambda s: s["packages"][-1].update(filesAnalyzed=0),
        lambda s: s["relationships"][0].update(relationshipType="DEPENDS_ON"),
        lambda s: s["relationships"][1].update(relatedSpdxElement="SPDXRef-Package-0"),
    ):
        changed = copy.deepcopy(original_sbom)
        change(changed)
        with refused():
            verify(repack(s=changed))
    changed = copy.deepcopy(original_proof)
    changed["bytes"]["installed"] -= 1
    with refused("installation size"):
        verify(repack(p=changed))
    assert repack() == anchor
    with refused():
        check.verify(dest, "0" * 40, target, anchor)
    with refused("Invalid target"):
        check.verify(dest, revision, "unsupported", anchor)
    proof.unlink()
    proof.symlink_to(source / proof.name)
    with refused():
        verify(anchor)
    proof.unlink()
    os.link(sbom, proof)
    with refused("regular file"):
        verify(anchor)
    proof.unlink()
    assert repack() == anchor
    proof.unlink()
    os.mkfifo(proof)
    with refused():
        verify(anchor)
    proof.unlink()
    assert repack() == anchor
    with archive.open("ab") as out:
        out.write(b"changed")
    with refused("Archive checksum"):
        verify(anchor)


if __name__ == "__main__":
    base = Path(sys.argv[1]).resolve()
    headers()
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-candidate-") as tmp:
        exercise(base, Path(tmp), base.parent.name, base.name)
    print(refusals, "inconsistent release records, archive entries and file types rejected")
