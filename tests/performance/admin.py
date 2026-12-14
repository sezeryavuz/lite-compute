"""Exercise two offline builds, a real GiB of uploads and independent rehashing."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "contract"))
from client import service, sha
from host_client import Client, check, migrated, primary
from sample import Sample, allocated, usage

now = time.monotonic
gib = 2**30


def padding(c):
    d = c.dataset("One GiB of synthetic calibration notes")
    schema = {"format": "csv", "columns": [{"name": "note", "id": "note", "type": "text"}]}
    sources = []
    for i in range(8):
        token = f"line {i:02d} ".encode()
        record = (token * 4096)[:32767] + b"\n"
        data = b"note\n" + record[5:] + record * 4095
        assert len(data) == 128 * 2**20
        version = c.upload(d, data, schema)
        assert version["table"]["rows"] == 4096 and version["raw"]["sha256"] == sha(data)
        sources.append((version["id"], sha(data), version["table"]["typed"]))
    return sources


def new_environment(data, version, binary):
    # Change just two JSON strings. Reserializing numbers could hide
    # other changes to the original environment file.
    initial = json.loads(data)

    def entry(field, text):
        return (json.dumps(field) + ":" + json.dumps(text)).encode()

    for field, value in (("build", version), ("binary", binary)):
        prior = entry(field, initial[field])
        assert data.count(prior) == 1
        data = data.replace(prior, entry(field, value), 1)
    return data


def unchanged(c, items, version, newer, original, binary):
    """An environment-only update must leave each study and all 27 digests intact."""
    from exchange_details import reference

    evidence = {}
    for case in "ABC":
        ref = items[case]
        v = c.get("/versions/" + ref["version"])
        run = c.get("/runs/" + ref["run"])
        assert run["version"] == ref["version"] and run["result"]["hashes"] == ref["hashes"]
        assert len(ref["hashes"]) == 27
        start = now()
        bundle = c.export(run)
        reference(case, bundle[0])
        source = bundle[0]["environment.json"]
        assert json.loads(source)["binary"] == original
        expected = new_environment(source, version, binary)
        assert (source != expected) is newer
        recovered = c.replay(v, bundle)
        after = now()
        path = "/runs/" + run["id"] + "/replays"
        _, headers = c.call("POST", path + "/preview")
        repeated = c.wait(c.post(path, {}, match=headers["ETag"]))
        end = now()
        assert len({run["id"], recovered["id"], repeated["id"]}) == 3
        for result in (recovered, repeated):
            assert result["environment"]["build"] == version
            assert result["environment"]["implementations"] == run["environment"]["implementations"]
            assert result["result"]["hashes"] == ref["hashes"]
            assert result["result"]["estimates"] == run["result"]["estimates"]
            assert result["result"]["counts"] == run["result"]["counts"]
            report = result["verification"]
            assert report["cache"] is False and report["state"] == "exact match"
            assert report["environmentChanged"] is newer
            assert report["first"] == ("environment" if newer else "")
            assert (report["differences"] or []) == (["environment"] if newer else [])
            files, _ = c.export(result, "recipe")
            assert files["environment.json"] == expected
            assert json.loads(files["result.json"])["environment"] == sha(expected)
            if newer:
                assert report["environmentDigests"] == [sha(source), sha(expected)]
            else:
                assert "environmentDigests" not in report
        assert c.get("/runs/" + run["id"]) == run
        evidence[case] = dict(
            digest=sha(json.dumps(ref["hashes"], sort_keys=True, separators=(",", ":")).encode()),
            fields=len(ref["hashes"]),
            environments=[sha(source), sha(expected)],
            environmentChanged=newer,
            core=ref["hashes"]["core"],
            diagnostic=ref["hashes"]["diagnostics"],
            transferSeconds=round(after - start, 6),
            localSeconds=round(end - after, 6),
        )
    return evidence


def changed(c, items, result, *, annotations=False):
    """For the Apple silicon test pair, bind both sets of results to the frozen layers."""
    from admin_records import candidate as measured
    from study_identity import (
        checksum,
        current,
        mac_layers,
        new_preparation,
        pre_annotation_preparation,
        reader,
    )
    from update_pair import check_layers

    recorded = {}

    def compare(case, earlier, now):
        assert case not in recorded and earlier["version"] == now["version"]
        assert earlier["result"]["counts"] == now["result"]["counts"]
        digests = []
        for i, run in enumerate((earlier, now)):
            environment = run["environment"]
            assert environment["build"] == result[("prior", "candidate")[i]]
            assert environment["binary"] == result["binaries"][i]
            hashes = run["result"]["hashes"]
            if annotations:
                assert environment["implementations"] == dict(
                    parser=reader,
                    analysis=current,
                    transform=pre_annotation_preparation if i == 0 else new_preparation,
                )
                assert hashes == mac_layers(case, prior_annotations=i == 0)
            else:
                legacy = i == 1 and result["candidate"] == measured
                assert hashes == mac_layers(case, prior_lines=i == 0, prior_ranks=legacy)
            digests.append(checksum(hashes))
        recorded[case] = digests

    reports = migrated(c, items, inspect_layers=compare)
    assert set(recorded) == set("ABC")
    check_layers(reports, preparation_only=annotations)
    result["layers"] = recorded
    return reports


def run(folder, old, new, stable, same_recipes=False, *, annotations=False):
    if annotations:
        from admin_records import annotation_binaries, annotation_candidate, annotation_prior
        from spill import identity

        # Verify the selected pair before generating or committing any uploads.
        assert [identity(p) for p in (old, new)] == [
            dict(revision=version, binary=digest)
            for version, digest in zip(
                (annotation_prior, annotation_candidate), annotation_binaries, strict=True
            )
        ]
        same_recipes = True
    primary_dir = folder / "library"
    saved = folder / "snapshot"
    latest = folder / "controls"
    restored = folder / "rollback"
    assert shutil.disk_usage(folder).free >= 6 * gib
    result = {"free": shutil.disk_usage(folder).free}
    assert not (stable and same_recipes)
    if stable or same_recipes:
        result["binaries"] = [sha(Path(path).read_bytes()) for path in (old, new)]
        assert result["binaries"][0] != result["binaries"][1]
    seconds = {}

    def cmd(exe, *args):
        p = subprocess.run(
            [exe, *args],
            env={"PATH": "/usr/bin:/bin", "HOME": str(folder)},
            capture_output=True,
            text=True,
            timeout=600,
        )
        assert p.returncode == 0, (args[0], p.returncode)
        return p.stdout.strip()

    begin = now()
    with service(primary_dir, profile="laptop", executable=old) as (host, code, proc):
        with Sample(proc.pid, primary_dir) as s:
            c = Client(host, code)
            refs = primary(c, historical=not (stable or same_recipes))
            sources = padding(c)
            recording = c.get("/storage")
            result["prior"] = c.get("/runs/" + refs["A"]["run"])["environment"]["build"]
            result["sourceBytes"] = 8 * 128 * 2**20
            result["saved"] = recording["usage"]["saved"]
            assert result["saved"] >= gib
            # A subsequent withdrawal must also be observed by the older build.
            spare = c.dataset("Withdrawal rehearsal")
            initial = now()
        result["peak"] = s.peak
    seconds["prepare"] = initial - begin
    t = now()
    digest = cmd(old, "backup", "--data", primary_dir, "--out", saved)
    seconds["backup"] = now() - t
    t = now()
    count = int(cmd(new, "verify-backup", "--from", saved, "--sha256", digest))
    assert count > gib
    seconds["verify"] = now() - t
    t = now()
    raw = (saved / "index.json").read_bytes()
    assert sha(raw) == digest
    index = json.loads(raw)
    total = 0
    for obj in [index["catalogue"], *index["objects"]]:
        path = (
            saved / "objects" / obj["id"] if obj is not index["catalogue"] else saved / "catalog.sqlite"
        )
        total += path.stat().st_size
        with path.open("rb") as file:
            assert hashlib.file_digest(file, "sha256").hexdigest() == obj["sha256"]
    assert count == total
    result.update(verifiedBytes=count, snapshotBytes=allocated(saved)["total"])
    seconds["independentRead"] = now() - t
    seconds["backupAndChecks"] = now() - initial

    def validate(c, newer=False):
        assert recording["limits"] == c.get("/storage")["limits"]
        assert c.get("/settings/providers")["connected"] is False
        for vid, original, typed in sources:
            v = c.get("/versions/" + vid)
            assert v["raw"]["sha256"] == original and v["table"]["typed"] == typed
        if same_recipes and newer:
            return changed(c, refs, result, annotations=annotations)
        if stable or same_recipes:
            binaries = result["binaries"]
            return unchanged(
                c,
                refs,
                result["candidate" if newer else "prior"],
                newer,
                binaries[0],
                binaries[int(newer)],
            )
        return migrated(c, refs) if newer else check(c, refs, True)

    start = now()
    change = json.loads(cmd(new, "migrate", "--data", primary_dir, "--out", folder / "migration"))
    assert change["schema"] == 2
    if same_recipes:
        assert change == dict(schema=2, applied=False, previous=2)
        assert not (folder / "migration").exists()
    result["migrated"] = change["applied"]
    seconds["migration"] = now() - start
    with service(primary_dir, False, executable=new) as (host, code, _):
        seconds["updateToReady"] = now() - initial
        c = Client(host, code)
        result["candidate"] = c.get(
            "/runs/"
            + c.fit(
                c.get("/versions/" + refs["A"]["version"]), c.get("/runs/" + refs["A"]["run"])["recipe"]
            )["id"]
        )["environment"]["build"]
        assert result["candidate"] != result["prior"]
        result["updatedReplays"] = validate(c, True)
        assert spare in [x["id"] for x in c.get("/datasets")["items"]]
        c.post("/datasets/" + spare + "/revoke")
        rollback = now()
    control = cmd(new, "controls", "--data", primary_dir, "--out", latest)
    cmd(
        old,
        "restore",
        "--data",
        restored,
        "--from",
        saved,
        "--sha256",
        digest,
        "--controls",
        latest,
        "--controls-sha256",
        control,
    )
    with service(restored, False, executable=old) as (host, code, _):
        seconds["rollbackToReady"] = now() - rollback
        c = Client(host, code)
        assert spare not in [x["id"] for x in c.get("/datasets")["items"]]
        result["restoredReplays"] = validate(c)
    seconds["updateAndRollback"] = now() - initial
    result["seconds"] = {k: round(v, 6) for k, v in seconds.items()}
    result["cpuSeconds"], result["processHighWater"] = usage()
    result["versionChecks"] = len(sources) + len(refs)
    result["withdrawalPreserved"] = True
    print(json.dumps(result, separators=(",", ":")), flush=True)
    assert seconds["backupAndChecks"] <= 600 and seconds["updateAndRollback"] <= 1800


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    pair = parser.add_mutually_exclusive_group()
    pair.add_argument(
        "--same-methods", action="store_true", help="Use two builds with identical study implementations"
    )
    pair.add_argument(
        "--same-recipes",
        action="store_true",
        help="Verify the reviewed Apple silicon pair with changed implementations and the same recipes",
    )
    pair.add_argument(
        "--field-annotations",
        action="store_true",
        help="Require both pinned Apple silicon binaries from the field annotation trial",
    )
    parser.add_argument("builds", nargs=2, metavar="EXECUTABLE")
    options = parser.parse_args()
    old, new = [str(Path(s).resolve(strict=True)) for s in options.builds]
    assert not os.path.samefile(old, new)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-admin-") as path:
        run(
            Path(path),
            old,
            new,
            options.same_methods,
            options.same_recipes,
            annotations=options.field_annotations,
        )
