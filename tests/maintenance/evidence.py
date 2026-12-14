"""Validate the evidence register offline. Old results never imply a new pass."""

# SPDX-License-Identifier: Apache-2.0
import contextlib
import hashlib
import io
import json
import math
import re
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "performance"))
import browser_records
import first_report
from admin_records import verify_pair
from exchange_review import review
from service_meter import period
from study_identity import mac_layers
from update_pair import check_layers

# The historical inventory covers older files with no numerical payload.
# Pin the later captures separately from the independent answers.
captures = {
    ("06b88314580e01d53b50bef65be5450a18350af2", "linux"): (
        "linux-arm64",
        "32c048d0f6239c3e6a97eace103a57c77125e0cfe1fa847b4e0a03af5cd486b1",
        "78829044c8053059746031f44d5998afe93520f7b1dc132eb27d24f362d7fa8d",
        "257a5ba758e3eac88a577d9f43606f81b3424e341bbab7421c325425ab4706f0",
    ),
    ("06b88314580e01d53b50bef65be5450a18350af2", "mac"): (
        "darwin-arm64",
        "2d93c7b80a908f336fdf0559e5f2d02b13323bba6ac7ad177be78ffbb379bd68",
        "78829044c8053059746031f44d5998afe93520f7b1dc132eb27d24f362d7fa8d",
        "8e18681a518b0a3e141906d6d9f5ec9805ee1d4264173149ba05a1292aa12f12",
    ),
    ("d0c93c527de9ea90d5c073462efa43cab2d60363", "linux"): (
        "linux-arm64",
        "e1e433f7b7c86bf4ac266528f21c641223198c7bdc5ef4765a1cf623fd140a5b",
        "3ba0a4b995316642743e095f5eaa0e588e91a23efa9f480b6c92981edfd5d1ce",
        "44647fc96f0e618d21bcd6f19c69734521a31636e1193919324091320abca81f",
    ),
    ("d0c93c527de9ea90d5c073462efa43cab2d60363", "mac"): (
        "darwin-arm64",
        "5278959a32f1a8ce2227042c29a9fc0c0f8b77710890e50d9079d09482954533",
        "3ba0a4b995316642743e095f5eaa0e588e91a23efa9f480b6c92981edfd5d1ce",
        "43251cbfbbcf264aa5fc6a8155ce177ef5723322b9ed588b904918d27701058f",
    ),
}


# Connect the startup observations to the same executables as the timed
# studies. Earlier startup files need not have a corresponding timed run.
starts = {
    "cold-06b8831": (
        "efd81a24d5e8cbdc32a4ae9e129b4dedb487ebfdf5157262a76820ac45687b33",
        "a888edc4c0a01b88cda99b88da6f768b63468bf5aa0ec2a694a1c07719a12960",
    ),
    "cold-mac-06b8831": (
        "30dafc9bc3f86fb8f89777416cc002ae890839a3fb9fbcf386bb5f2fd0d99c2a",
        None,
    ),
    "cold-d0c93c5": (
        "48ed765ce93ce7519c63961b246acddc6faf145dd09c14f8d56809c3384b3baa",
        "adf75738b7037e610e8131e483655f68fe7b484d5f15eae26c50a8bf9c519c8b",
    ),
    "cold-mac-d0c93c5": (
        "df119e23a0c99bf5443c014ad40c59f58b0804cda34a51e0067964f094a357e2",
        None,
    ),
}


def check_launches(path, host, revision, target, binary):
    from report import cold

    name = ("cold-mac-" if host == "mac" else "cold-") + revision[:7]
    expected, image = starts[name]
    raw = (path / (name + ".jsonl")).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    stats = cold([json.loads(line) for line in raw.splitlines()])
    assert stats["revision"] == revision and stats["platform"] == target
    assert stats["binary"] == binary and stats.get("image") == image
    assert not stats["exceeded"] and stats["trials"] == 20
    assert stats["idle"]["workers"] == 0
    assert stats["idle"]["samples"] == (301 if image else 300)


def table_controls(path):
    from study_table import read, render

    runs = read(path / "run-mac-d0c93c5.jsonl")
    starts = read(path / "cold-mac-d0c93c5.jsonl")
    linux = read(path / "cold-d0c93c5.jsonl")
    assert len(render(starts, runs).splitlines()) == 17
    refusals = 0
    for field, value in (
        ("binary", "a" * 64),
        ("revision", "b" * 40),
        ("platform", "linux-arm64"),
        ("profile", "small"),
    ):
        altered = [dict(row, **{field: value}) if "launch" in row else row for row in starts]
        try:
            render(altered, runs)
        except AssertionError:
            refusals += 1
    # A valid launch trace from the other platform is still a mismatch.
    try:
        render(linux, runs)
    except AssertionError:
        refusals += 1
    assert refusals == 5


def check_captures(path, *, full):
    from journey_integrity import digest, sources
    from report import report

    table_controls(path)
    known = set()
    for (revision, host), (target, binary, instruments, expected) in captures.items():
        assert re.fullmatch("[0-9a-f]{40}", revision)
        file = path / f"run-{host}-{revision[:7]}.jsonl"
        known.add(file)
        check_launches(path, host, revision, target, binary)
        assert hashlib.sha256(file.read_bytes()).hexdigest() == expected
        if revision == "06b88314580e01d53b50bef65be5450a18350af2":
            from study_table import read, render

            stem = "cold-mac" if host == "mac" else "cold"
            launches = path / f"{stem}-{revision[:7]}.jsonl"
            table = render(read(launches), read(file))
            assert (path / "performance.md").read_text().count(table) == 1
        results = list(report(file))
        assert len(results) == 6
        for row in results:
            assert row["revision"] == revision and row["target"] == target
            assert row["binary"] == binary and row["instruments"] == instruments
            assert not row["exceeded"] and row["trials"] == 30 and row["errors"] == 0
        if full:
            # Read the named objects as bytes. Do not execute historical code.
            files = {}
            for name in sources:
                data = subprocess.check_output(["git", "cat-file", "blob", revision + ":" + name])
                files[name] = hashlib.sha256(data).hexdigest()
            assert digest(files) == instruments
    found = set()
    for file in path.glob("run-*.jsonl"):
        with file.open("rb") as src:
            if "binary" in json.loads(src.readline()):
                found.add(file)
    assert known == found
    print(
        len(found),
        "numerical series checked. Historical measurement sources:",
        "verified" if full else "unavailable in shallow clone",
    )


# Hash the observations independently of the rules that summarize them.
# Earlier measurements before the driver recorded its sources can still
# be checked against their exact observations and expected table digests.
spill_hashes = {
    "spill-mac-06b8831": "0d116ad2935863271e96aadd8a12f74ef2cbd75238c2ef700eb6fef442cd1a55",
    "spill-direct-linux-403d624": "1a68e883f51fb6e5bc8447be28f3b8e92a1bc110afd905633790f81a5a1dbf1c",
    "spill-large-mac-368aaf3": "4cb8f8d00e021470a3d09a2f2ffe9e3931745fa4804bb79a05def2e22acd2d27",
    "spill-large-mac-a14a4dd": "e7327a7d39cc2d61f45846c89e3d6e999d0ddfe9515e0469a0aa17772ebc2b4e",
    "spill-large-mac-f301b41": "d86b4d973114dd2901447d6efa1710a9ea294446941e5b25b035973248ac1e6d",
    "spill-linux-3938a6b": "f6b1abef15a86ac3c39f6581c1ec851263bc04e7c3477f383e9cd38e024dc301",
    "spill-linux-96218f9": "933d14933bc8d5c3ba60736fda06ccbf61e1e6766271f2e57b0e8c8d6af0778a",
    "spill-mac-2223e1e": "fb35b14dda2f67a13bedee7eba3ae1f4193209d5f3d8e7bc38ca6918277aee72",
    "spill-mac-4a08381": "20a9458739e7d52b2429342d66a9f8fe3f428b561bac2d5efc951207a5dc7013",
    "spill-mac-4cfe54a": "c6b8f156a39b093040af08dcfb3c2328b44e78933ca579f488cb591d096c399d",
    "spill-mac-96218f9": "7485171e6f8ecc2577b86bbc45e402eea1eea1591e4784d15d030c127b7db6a4",
    "spill-mac-f301b41": "28837c421ecb5281db3416d423f2c740544fb702c8b693c4f1ab2834ee9a2e75",
    "spill-raw-linux-6b939a1": "b7d2d2a21c1d25d20ed2f75b34c88261ecc3f25e6521376acec82058d0fb53ac",
    "spill-raw-linux-6cd644f": "03ec437ba9231f9761472787d83bb170cdbb1bd43baf1eba6b79ffaa21278a6e",
    "spill-raw-linux-3fdeddc": "03f646e1010212e7208223d65387c2fea1410891500acbca53defb38a86dee3e",
}


def check_first_results(path, *, full):
    source = path / "first-mac-249ee0a.jsonl"
    assert (
        hashlib.sha256(source.read_bytes()).hexdigest()
        == "4bee37577a4b0c62dcca4c239a98bb6e4a29fc738553bfcfb8a0924367fb3592"
    )
    rows = first_report.read(source)
    summary = first_report.check(rows)
    assert rows[0]["revision"] == "249ee0ac1fc6e3bb4bdedd6083df2512744141be"
    assert rows[0]["binary"] == "b43af9ff61a7799391fb86ea1d5690e29652d676c011fe9c8d3aa688996a53ff"
    assert (path / "performance.md").read_text().count(first_report.table(summary)) == 1
    if full:
        first_report.confirm(rows, "ea1d0bd9146958409efa026df2cec20e1d328022")
    assert first_report.refuse(rows) == 19
    print("62 fresh browser studies verified, 19 alterations refused")


def check_spills(path, *, full):
    from report import spill

    assert {p.stem for p in path.glob("spill-*.jsonl")} == spill_hashes.keys()
    verified = 0
    for name, expected in spill_hashes.items():
        raw = (path / (name + ".jsonl")).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == expected
        rows = [json.loads(line) for line in raw.splitlines()]
        series = spill(rows, require_drills=name == "spill-large-mac-368aaf3")
        assert not series["exceeded"] and series["revision"].startswith(name.split("-")[-1])
        if series["revision"] == "06b88314580e01d53b50bef65be5450a18350af2":
            system = "linux" if "image" in rows[0] else "mac"
            assert rows[0]["binary"] == captures[(series["revision"], system)][1]
            if system == "linux":
                assert rows[0]["image"] == starts["cold-" + series["revision"][:7]][1]
        if not full or "instruments" not in rows[0]:
            continue
        reader = series["revision"]
        if name == "spill-mac-4cfe54a":
            # This executable predates its measurement harness.
            reader = "5902de03092f0e2fbc8cbe9d162fb68af6207d8d"
        combined = hashlib.sha256()
        for file in (
            "contract/client.py",
            "contract/formats.py",
            "performance/sample.py",
            "performance/spill.py",
            "performance/spill_series.py",
            "performance/report.py",
        ):
            contents = subprocess.check_output(["git", "cat-file", "blob", reader + ":tests/" + file])
            combined.update(hashlib.sha256(contents).digest())
        assert combined.hexdigest() == rows[0]["instruments"]
        verified += 1
    print(len(spill_hashes), "spill files checked.", verified, "historical instrument sets verified")


def register(data):
    records = {}
    for line in data.splitlines():
        if not line.startswith("|"):
            continue
        label, rev, status, result = [s.strip() for s in line.strip("|").split("|")]
        if label in {"Experiment", "Area", "---"}:
            continue
        assert label and label not in records and result
        assert status in {"passed", "failed", "untested", "blocked"}
        assert re.fullmatch("[0-9a-f]{7,40}", rev)
        records[label] = rev, status
    assert records
    return records


def host_trial(path, browser=False):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    # Limit the older counter-only format to archived trials that used it.
    old = {"15bdf02", "27ba249", "53a901e", "67db522", "8463f08", "965604e", "ebdd9ac"}
    return summarize(path.name, rows, browser, historical=path.stem.split("-")[-1] in old)


def summarize(label, rows, browser=False, *, historical=False):
    assert rows[-1]["status"] == "verified", label
    expected = 3 if browser else 4
    usage = [r["resources"] for r in rows if "resources" in r]
    assert len(usage) == expected and all(0 < t["cgroupPeak"] <= 2**30 for t in usage)
    assert all(math.isfinite(t["duration"]) and t["duration"] > 0 for t in usage)
    assert all(0 < t["meanMemory"] <= t["cgroupPeak"] and t["cpuUs"] > 0 for t in usage)
    if not historical or any("elapsedNs" in t or "samples" in t for t in usage):
        sampling = period(rows)
        print(label, "sampled interval", json.dumps(sampling, sort_keys=True))
    else:
        total = sum(t["duration"] for t in usage)
        print(
            label,
            "cgroup mean",
            round(sum(t["duration"] * t["meanMemory"] for t in usage) / total),
            "peak",
            max(t["cgroupPeak"] for t in usage),
            "CPU seconds since launch",
            sum(t["cpuUs"] for t in usage) / 1e6,
            "elapsed",
            round(total, 5),
        )
    return {key: value for row in rows for key, value in row.items() if key != "resources"}


def runner_stages(rows):
    stages = (
        "initialBytes ready",
        "studies usage",
        "boundaries",
        "dimensions",
        "overload",
        "resources",
        "recovered replacement1",
        "verification",
        "resources",
        "backupBytes backupSeconds replacement2",
        "updatedReadback",
        "resources",
        "replays rollbackSeconds usage",
        "resources",
        "executions memoryMeasured status",
    )
    assert [sorted(row) for row in rows] == [stage.split() for stage in stages]
    for row in rows:
        if "resources" in row:
            obj = row["resources"]
            for k in ("cgroupPeak", "meanMemory", "rss", "cpuUs", "processes"):
                assert type(obj[k]) is int and obj[k] > 0
            assert 0 < obj["rss"] and obj["workerHighWater"] >= obj["worker"] >= 0
        if "usage" in row:
            u = row["usage"]
            assert 0 < u["saved"] <= 2**30
    for i, key in ((7, "verification"), (10, "updatedReadback"), (12, "replays")):
        t = rows[i][key]
        assert set(t) == set("ABC") and all(math.isfinite(v) and v > 0 for v in t.values())


def runner_measurement(obs, *, historical=False):
    """Check one experiment before comparing results across machines."""
    rows = obs["observations"]
    runner_stages(rows)
    s = summarize(str(obs["job"]), rows, historical=historical)
    assert s["executions"] == 4 and s["memoryMeasured"] is True
    assert 0 < s["ready"] <= 5 and s["recovered"]["revalidated"] == 4
    assert s["overload"]["capacity"] == {"active": 1, "queued": 4, "slotsUsed": 1}
    assert s["overload"]["duplicates"] == 20
    assert 0 < s["overload"]["ack"] <= 1 and 0 < s["overload"]["stopped"] <= 2
    assert s["boundaries"] == {"designRows": 125000, "cells": 1000000, "sourceWidth": 128}
    assert s["dimensions"] == dict(
        designColumns=32, matrixColumns=16, vectorRows=150000, vectorCells=1000000
    )
    assert all(0 < s[k] <= 1800 for k in ("replacement1", "replacement2", "rollbackSeconds"))
    assert 0 < s["backupSeconds"] <= 600 and s["backupBytes"] > 0
    assert set(s["studies"]) == set(s["replays"]) == set("ABC")
    assert s["usage"]["scratch"] == s["usage"]["staging"] == s["usage"]["reserved"] == 0
    for k, entry in s["studies"].items():
        assert re.fullmatch("[0-9a-f]{64}", entry["core"])
        assert 0 < entry["fit"] <= entry["elapsed"] and s["replays"][k] > 0
    return s


def core_differences(summaries):
    reference, *others = summaries
    return {
        (i, k)
        for i, summary in enumerate(others, start=1)
        for k, entry in summary["studies"].items()
        if entry["core"] != reference["studies"][k]["core"]
    }


def runner_series(path, series):
    assert len(series) == len({s["run"] for s in series}) == len({s["job"] for s in series}) == 3
    revision = series[0]["revision"]
    assert path.stem == "runner-" + revision[:7] and re.fullmatch("[0-9a-f]{40}", revision)
    summaries = []
    assert series[0]["checkout"] == revision
    assert series[1]["checkout"] == series[2]["checkout"] != revision
    assert len({obs["tree"] for obs in series}) == 1
    for obs in series:
        assert all(re.fullmatch("[0-9a-f]{40}", obs[k]) for k in ("checkout", "tree"))
        assert obs["revision"] == revision and re.fullmatch("[0-9a-f]{64}", obs["image"])
        assert all(type(obs[k]) is int and obs[k] > 0 for k in ("run", "job"))
        summaries.append(runner_measurement(obs, historical=path.stem == "runner-8463f08"))
    assert not core_differences(summaries)
    assert (
        summaries[0]["studies"]["A"]["core"]
        == json.loads(Path("testdata/vectors.json").read_bytes())["core"][0]
    )
    return revision


def runner_faults(path, series):
    # Mutate disposable in-memory copies only.
    faults = (
        lambda s: s.pop(),
        lambda s: s[1].update(job=s[0]["job"]),
        lambda s: s[1].update(checkout=s[0]["checkout"]),
        lambda s: s[2].update(tree="0" * 40),
        lambda s: s[2].update(revision="f" * 40),
        lambda s: s[0]["observations"].pop(6),
        lambda s: s[0]["observations"][1]["studies"]["C"].update(core="f" * 64),
        lambda s: s[1]["observations"][2]["boundaries"].update(designRows=125001),
        lambda s: s[1]["observations"][4]["overload"].update(duplicates=19),
        lambda s: s[1]["observations"][5]["resources"].update(cgroupPeak=2**30 + 1),
        lambda s: s[2]["observations"][8]["resources"].update(duration=float("nan")),
        lambda s: s[2]["observations"][10]["updatedReadback"].pop("B"),
        lambda s: s[2]["observations"][12]["usage"].update(scratch=1),
        lambda s: s[2]["observations"][14].update(status="cancelled"),
    )
    for fault in faults:
        damaged = deepcopy(series)
        fault(damaged)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                runner_series(path, damaged)
        except AssertionError:
            continue
        raise AssertionError("Malformed hosted trial accepted")
    print(len(faults), "invalid runner comparisons rejected")


def check_runner(directory):
    commits = set()
    for path in sorted(directory.glob("runner-*.jsonl")):
        series = [json.loads(line) for line in path.read_text().splitlines()]
        revision = runner_series(path, series)
        if subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"]).strip() == b"false":
            tree = subprocess.check_output(["git", "rev-parse", revision + "^{tree}"]).decode().strip()
            assert series[0]["tree"] == tree
        commits.add(revision)
        runner_faults(path, series)
    assert commits
    return commits


def check_replacements(replays, revision):
    assert set(replays) == {"A", "B", "C"}
    assert all(item["seconds"] > 0 for item in replays.values())
    assert not replays["A"].get("reviewedReplacement")
    assert replays["A"]["changedImplementations"] == []
    assert replays["B"]["changedImplementations"] == ["method", "parser", "transform"]
    assert replays["C"]["changedImplementations"] == ["method", "parser"]
    if revision in {"27ba249", "67db522", "6acc320", "8a38690", "ebdd9ac", "53a901e"}:
        assert "reviewedReplacement" not in replays["B"]
        assert bool(replays["C"].get("reviewedReplacement")) == (revision == "53a901e")
        return
    assert replays["B"]["reviewedReplacement"] is True
    assert replays["C"]["reviewedReplacement"] is True
    assert replays["B"]["differentHashes"] == [
        "core",
        "estimates",
        "method",
        "parser",
        "recipe",
        "summary",
        "transform",
    ]
    if revision == "965604e":
        assert replays["C"]["differentHashes"] == ["method", "parser", "recipe"]
        assert "tailLabels" not in replays["C"]
        return
    assert replays["C"]["tailLabels"] == 3
    assert replays["C"]["differentHashes"] == ["core", "estimates", "method", "parser", "recipe"]


def administration(record):
    old, new = record["prior"], record["candidate"]
    assert old != new and all(re.fullmatch("[a-f0-9]{40}", s) for s in (old, new))
    assert record["migrated"] is False and record["withdrawalPreserved"] is True
    assert record["sourceBytes"] == 2**30 and record["versionChecks"] == 11
    assert record["free"] >= 6 * 2**30
    for key in ("saved", "verifiedBytes", "snapshotBytes"):
        assert type(record[key]) is int and record[key] > record["sourceBytes"]
    times = record["seconds"]
    fields = {
        "prepare",
        "backup",
        "verify",
        "independentRead",
        "backupAndChecks",
        "migration",
        "updateToReady",
        "rollbackToReady",
        "updateAndRollback",
    }
    assert times.keys() == fields

    for value in times.values():
        browser_records.positive(value)
    assert (
        sum(times[k] for k in ("backup", "verify", "independentRead")) <= times["backupAndChecks"] + 2e-6
    )
    assert times["backupAndChecks"] <= 600 and times["updateAndRollback"] <= 1800
    assert times["backupAndChecks"] + times["migration"] <= times["updateToReady"]
    observed = times["updateToReady"] + times["rollbackToReady"]
    return old, new, times, observed


def continuity(record):
    old, new, times, observed = administration(record)
    legacy = new == "9e150b2d5a31d88525d713787df441c1d926d162"
    earlier_keys = new == "c54528e8f39872e04e43e89604eeba87a9264a22"
    assert ("binaries" in record) == (not legacy)
    if not legacy:
        binaries = record["binaries"]
        assert type(binaries) is list and len(binaries) == len(set(binaries)) == 2
        assert all(re.fullmatch("[0-9a-f]{64}", h) for h in binaries)
    environments = {}
    if legacy:
        assert old == "6529b0065800b389409fd577ad3c5d022bd4341a"
    elif earlier_keys:
        assert old == "3f331f1caa0b0aee4c0157413206577b4d13d608"
        assert binaries == [
            "7c772712de69324b2618c837edcb45d89f00419ec0f8720b9d9141f2cae0e3a3",
            "896ad2e7fe4fbbcc802859f47d124218f4a907bb13eb53f5e8ab31dc8c1f6e48",
        ]
        # Replacing only the executable digest and build identifier in
        # the prior environment gives the expected updated file hash.
        base = "270c3ab2af929167d8b0278395078df6242d20c6d4648578e48f5c418b49efc2"
        updated = "5a73c3bfbeed0f9a7d5b8ca7f5157749080bbcb13403d56b0ba46401ec80cd4a"
        environments.update(original=base, restoredReplays=base, updatedReplays=updated)
    elif new == "aa13a37d026b92c17c2576fd210b69cc505f54d1":
        # The source is the prior environment. Change only the build and
        # the executable hash when projecting the update.
        assert old == "4ed61ad5263a3195b523cc37fdd3ea790197e23b"
        assert binaries == [
            "bbe5ce2db5876b43066645cd74a12c44ac2f4bd9ad6dd77b92d505cc9ad40130",
            "379600230fd9868a4a3fe7d792a8288f63a37a95bef728ef40258b1bea27533e",
        ]
        base = "4fb5ad9fbca0ee1efd24982abd543c7bf874dcab9dae0d73a05e3877fca6d56f"
        updated = "a2a6bd9e757629f0c0683c8dc4632dc7a001af0135fa1ef3540926d28afabc79"
        environments.update(original=base, restoredReplays=base, updatedReplays=updated)
    else:
        # Both builds include the sampling-key reader. Derive the prior
        # environment from the independently transferred 4ed61ad export,
        # substituting only the earlier build and executable digest.
        assert new == "4ed61ad5263a3195b523cc37fdd3ea790197e23b"
        assert old == "aa1fcf72f525afe1bfa671bedf2982d4d2393dcb"
        assert binaries == [
            "2c2b442c2c0f74a30caff2259df5f82f70cd3029a1af2169b51efbea1ee32a73",
            "bbe5ce2db5876b43066645cd74a12c44ac2f4bd9ad6dd77b92d505cc9ad40130",
        ]
        base = "8989ed0ad5641dc5258958859d2dcfc3121494d124119cbdab990c58e4899750"
        updated = "4fb5ad9fbca0ee1efd24982abd543c7bf874dcab9dae0d73a05e3877fca6d56f"
        environments.update(original=base, restoredReplays=base, updatedReplays=updated)
    for phase in ("updatedReplays", "restoredReplays"):
        assert set(record[phase]) == set("ABC")
        for name, r in record[phase].items():
            # These tests use the fixed Apple silicon observations. Rebuild
            # the digest of all measurement layers from the earlier exports.
            if legacy:
                stored = Path("testdata/replay-8463f08") / (name + ".json")
                h = json.loads(stored.read_bytes())["hashes"]
            else:
                h = mac_layers(name, prior_keys=earlier_keys, prior_lines=not earlier_keys)
                source, target = r["environments"]
                for digest in (source, target):
                    assert re.fullmatch("[0-9a-f]{64}", digest)
                assert environments.setdefault("original", source) == source
                assert environments.setdefault(phase, target) == target
                assert (source != target) is (phase == "updatedReplays")
            assert r["fields"] == len(h) == 27
            assert r["environmentChanged"] is (phase == "updatedReplays")
            assert r["core"] == h["core"] and r["diagnostic"] == h["diagnostics"]
            encoded = json.dumps(h, sort_keys=True, separators=(",", ":")).encode()
            assert r["digest"] == hashlib.sha256(encoded).hexdigest()
            for key in ("transferSeconds", "localSeconds"):
                observed += browser_records.positive(r[key])
    assert observed <= times["updateAndRollback"] + 8e-6
    return old, new


def check_continuity(directory):
    commits = set()
    for path in sorted(directory.glob("continuity-*.json")):
        record = json.loads(path.read_bytes())
        old, new = continuity(record)
        commits.update([old, new])
        assert path.stem == "continuity-" + new[:7]
        faults = [
            ("restoredReplays", "B", "fields", 26),
            ("restoredReplays", "A", "environmentChanged", True),
            ("restoredReplays", "C", "digest", "0" * 64),
            ("updatedReplays", "C", "localSeconds", 0),
            ("updatedReplays", "A", "core", "0" * 64),
            ("updatedReplays", "C", "diagnostic", "f" * 64),
            ("updatedReplays", "B", "environmentChanged", False),
            ("seconds", "updateAndRollback", 1.0),
            ("seconds", "backupAndChecks", 601),
            ("prior", new),
            ("prior", "0" * 40),
            ("candidate", "1" * 40),
            ("withdrawalPreserved", False),
            ("migrated", True),
            ("versionChecks", 10),
        ]
        if "binaries" in record:
            faults.extend(
                [
                    ("binaries", [record["binaries"][0]] * 2),
                    ("binaries", record["binaries"][::-1]),
                    ("binaries", ["0" * 64, record["binaries"][1]]),
                    (
                        "updatedReplays",
                        "C",
                        "environments",
                        record["restoredReplays"]["C"]["environments"],
                    ),
                    ("restoredReplays", "B", "environments", ["0" * 64] * 2),
                    (
                        "updatedReplays",
                        "A",
                        "environments",
                        record["updatedReplays"]["A"]["environments"][::-1],
                    ),
                ]
            )
        for *keys, value in faults:
            altered = deepcopy(record)
            child = altered
            for k in keys[:-1]:
                child = child[k]
            child[keys[-1]] = value
            try:
                continuity(altered)
            except AssertionError:
                continue
            raise AssertionError("Incomplete rollback accepted")
        print(new[:7], "81 study digests and", len(faults), "altered continuity records checked")
    assert commits
    return commits


def reserve_trial(records, repaired):
    # Compare complete, typed records. Only whole 4 KiB blocks are charged
    # on this disposable ext4 volume. A release of the disk padding may
    # also reclaim directory bookkeeping, checked by the outer harness.
    block = 4096
    mib = 1 << 20
    boundary = 512 * mib
    initial = records[0]["initialFree"]
    assert type(initial) is int and 3072 * mib <= initial <= 4096 * mib and initial % block == 0
    expected = [
        dict(
            initialFree=initial, core="f337ff1d9f71253284c54fa89c1883f594d7cf87eccc105a749fae69845ff424"
        ),
        dict(free=536 * mib, headroom=16 * mib, refusal="worker"),
        dict(free=520 * mib, refusals=25, export=True, removal=True),
        *[
            dict(free=boundary + delta, read=True, receipt=True, ready=503 if delta < 0 else 200)
            for delta in [block, 0, -block]
        ],
    ]

    def refusal(op):
        return dict(free=boundary, operation=op, refused=True, created=False)

    expected.append(refusal("backup"))
    if repaired:
        end = records[-1]["free"]
        assert type(end) is int and abs(end - initial) <= mib and end % block == 0
        expected += [
            refusal("controls"),
            dict(aliasesRefused=3, verified=True),
            refusal("restore"),
            refusal("migrate"),
            dict(migration=True, original=True, restore=True),
            dict(reopened=True, replayed=True),
            dict(complete=True, free=end),
        ]
    else:
        expected.append(dict(free=boundary - block, operation="controls", refused=False, created=True))
    assert json.dumps(records, sort_keys=True) == json.dumps(expected, sort_keys=True)


def check_reserve(directory):
    versions = {
        "4ed61ad": "2a04f479146e1ea7aec23265ebef66727a7cf5119b4783141ca43f01eb8afe07",
        "aa13a37": "21c0422d5b900186f4eb5b7cb8779f26eb5448b183a6980b9706daaa58ec93e0",
        "06b8831": "c29695b146ff7b3ef93dbfd758e4c6f2421d670b0a593ea3d32295fc94b068be",
    }
    assert {p.stem for p in directory.glob("reserve-*.jsonl")} == {"reserve-" + v for v in versions}
    for version, expected in versions.items():
        payload = (directory / f"reserve-{version}.jsonl").read_bytes()
        assert hashlib.sha256(payload).hexdigest() == expected
        repaired = version != "4ed61ad"
        rows = [json.loads(line) for line in payload.splitlines()]
        assert payload == b"".join(
            json.dumps(r, sort_keys=True, separators=(",", ":")).encode() + b"\n" for r in rows
        )
        reserve_trial(rows, repaired)
        for n, item in enumerate(rows):
            altered = deepcopy(rows)
            key = next(k for k in item if k not in {"initialFree", "free"})
            altered[n][key] = None
            try:
                reserve_trial(altered, repaired)
            except AssertionError:
                continue
            raise AssertionError("Changed disk record accepted")
        print(version, "reserve boundary checked and", len(rows), "changes rejected")
    return next(reversed(versions))


def check_admin(directory):
    observed = []
    for path in sorted(directory.glob("admin-*.json")):
        trial = json.loads(path.read_bytes())
        revision = path.stem.split("-")[-1]
        assert re.fullmatch("[0-9a-f]{7,40}", revision)
        assert trial["candidate"].startswith(revision)
        for key in ("prior", "candidate"):
            assert re.fullmatch("[0-9a-f]{40}", trial[key])
        assert trial["candidate"] != trial["prior"]
        assert trial["sourceBytes"] == 2**30 and trial["versionChecks"] == 11
        assert trial["withdrawalPreserved"] is True
        assert 0 < trial["seconds"]["backupAndChecks"] <= 600
        assert 0 < trial["seconds"]["updateAndRollback"] <= 1800
        assert set(trial["restoredReplays"]) == set("ABC")
        if revision != "a2c9c44":
            assert trial["migrated"] is True
            check_replacements(trial["updatedReplays"], revision)
        observed.append(revision)
    assert observed
    return observed


# A current-to-current update and an older format migration have
# different invariants. Never infer which one to check from a test result.
unchanged_schema = {
    "06b8831": (
        "aae2e8aa02b98ad15bb1598fba00647e01822b25b1ad58f7355f2522629c23e2",
        "a888edc4c0a01b88cda99b88da6f768b63468bf5aa0ec2a694a1c07719a12960",
    ),
    "5cd8243": (
        "836cc81a73754003d2dba1c5549ae091f60b3f4da0f5a4b75559eafa803eb239",
        "aae2e8aa02b98ad15bb1598fba00647e01822b25b1ad58f7355f2522629c23e2",
    ),
    "8a89290": (
        "224f3528a73b0d36e4c8c5027309529be50dabd9174b449325d7f97c551b7a95",
        "836cc81a73754003d2dba1c5549ae091f60b3f4da0f5a4b75559eafa803eb239",
    ),
    "723be15": (
        "7ad12ca910a6d060cb85b809470064d07ffd594e4a6730b1fc69634528da5bd7",
        "224f3528a73b0d36e4c8c5027309529be50dabd9174b449325d7f97c551b7a95",
    ),
    "6cd644f": (
        "d1a1e6f26e7121651c6a8c6e3ebdba2c7e5f412b072f52dd637b15f7ec8085c0",
        "7ad12ca910a6d060cb85b809470064d07ffd594e4a6730b1fc69634528da5bd7",
    ),
    "6b939a1": (
        "a922240c189918dbb6253525000effb879b4d21ff6840041eef2a9f8d0e0212c",
        "f448e330f0d6f58ec1b5ff4b06a1e333352027609a79a8137451a2bdf0e00311",
    ),
}


# Pair the transfer and rollback observations with the numerical cores
# checked in a separate timed study on this target.
def guest_receipts(directory):
    check_guest(
        directory,
        "06b8831",
        {
            "browser-current": "fa10b2bc5e00992329efdab89dad78012c643dfdd5837f2214a50bcbc389790b",
            "browser-upgrade": "5c5aa6959adeb9010d446602c1e5e1d9bed909e7e83a898333005074fdcc5942",
            "hosted": "9361331de7c57a91ebc585aab342d510e28945c5df0c339c8d3044718d064090",
            "hosted-current": "f85ea2077423e42409e302f82d232a42004bb02fba884d23a6d8208fe3aeda88",
        },
    )
    check_guest(
        directory,
        "5cd8243",
        {
            "browser-current": "65bf5f4ef84e6cf95e598873d4255c866cefa2abf449eb631c291d7b550106c2",
            "browser-upgrade": "a79e4c162cd30f042f613a9ef938ac7427497f7ec247302b125c10762560f6ec",
            "hosted": "5e659737f5faa5a7ccc078d6422b92eaeab11f0151a59f434db1a6e3ef50fc4f",
            "hosted-current": "182f23e7c4eb517742ddfbeb503a4adcb5965258eb737f5547ac8619ed57008c",
        },
    )
    check_guest(
        directory,
        "8a89290",
        {
            "browser-current": "b0427d444dca5c834c9e384ad2a8b0324cf6b1642df12b6750ae7f0e0cfc6432",
            "browser-upgrade": "3dab147f681d1665abd8a54d65c90c6674fca9fc221c691f074ac9f2ce4c09f1",
            "hosted": "140ee7940af236505d6905c76f502b3661ab04831e75ebb611cf64a8a03d922f",
            "hosted-current": "01049c952ed428520555761967e1addda74c6df7e2757d69045b142875a605b4",
        },
    )
    check_guest(
        directory,
        "6cd644f",
        {
            "browser-current": "3abe4dd14f14c0ba0eb5a4db546ad96a7bf6da4451e4aa9fadca3dcb44ddd67b",
            "browser-upgrade": "d53f479de27ea0188908f8fb0bba10dd0b08f2169e392506a6e23845922af3a5",
            "hosted": "e667d6fd8f097829143284537b84f5172acbe17b036d306727e96b10c5b9fddf",
            "hosted-current": "5b27da2ed91600155dc9da34fa1aa42148bcfceb857cc1fa3bf5bb9e4c7502cd",
        },
    )
    check_guest(
        directory,
        "723be15",
        {
            "browser-current": "76429ca6b5c68e61f06a376b37a22c101b5b97e616bbf918d3ff08c5eeb9bda4",
            "browser-upgrade": "e4ee5e054c080c1d07e4de28b4e7248fac10bc0d7ff0a3418ad6b490c9ca7bc7",
            "hosted": "13da270202ab5c7bd690e35720cd7565a5f7ec6b2b4e2ae210b767310ca89a17",
            "hosted-current": "e2597c52b20db27daf429a00e8e4e3eac2be7fbd5d6e2fa25e3048b904847963",
        },
    )


def check_guest(directory, revision, expected):
    from study_dispatch import studies

    trials = directory / "run-linux-d0c93c5.jsonl"
    reference = {
        entry["workload"]: entry["core"]
        for line in trials.read_bytes().splitlines()
        if (entry := json.loads(line))["trial"] == 0
    }
    for key, digest in expected.items():
        raw = (directory / f"{key}-{revision}.jsonl").read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest
        if key.startswith("browser"):
            continue
        index = 1 if key == "hosted-current" else 2
        batch = json.loads(raw.splitlines()[index])["studies"]
        assert batch == studies(
            {
                name: dict(
                    **{k: value for k, value in item.items() if k != "core"},
                    hashes={"core": item["core"]},
                )
                for name, item in batch.items()
            }
        )
        for name, item in batch.items():
            assert reference[name] == item["core"]
            if name in ("B", "C"):
                assert item["numerics"]["targets"] == ["NeoverseN1", "NeoverseN1"]
                assert item["numerics"]["arch"] == "arm64"
        assert batch["C"]["numerics"]["solverBits"] == "3c52ae2b782ae29a"


# These pairs change the coordinator or browser with identical worker
# sources. Bind each expectation to both image IDs before reading the report.
same_implementation_pairs = {
    unchanged_schema["8a89290"]: (
        "723be15e57fd389b60b3c48611126fa7567ba9ed",
        "8a8929075b0b022dc390ef0e37a1f3bcb488c44c",
    ),
    unchanged_schema["723be15"]: (
        "6cd644f6d76a1027c7f0c9386d07f4c232369ea8",
        "723be15e57fd389b60b3c48611126fa7567ba9ed",
    ),
}


# Only direct copies and conversions change. Match the serialized implementation
# difference in the preparation study, and the environment on all three runs.
preparation_pairs = {
    unchanged_schema["06b8831"]: (
        "5cd82433b4cb29a7850dba7eaaffa7173e0f55e5",
        "06b88314580e01d53b50bef65be5450a18350af2",
    ),
}


def confirm_workers():
    if subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"]).strip() != b"false":
        return
    scopes = (
        "workers",
        "internal/exact",
        "packaging/runtime.lock.json",
        "internal/runner/implementation.go",
    )
    assert not same_implementation_pairs.keys() & preparation_pairs.keys()
    for group, expected in (
        (same_implementation_pairs, []),
        (preparation_pairs, [b"workers/transforms.py"]),
    ):
        for previous, current in group.values():
            paths = subprocess.check_output(
                [
                    "git",
                    "diff",
                    "--name-only",
                    "--no-ext-diff",
                    "--no-renames",
                    previous,
                    current,
                    "--",
                    *scopes,
                ]
            )
            assert paths.splitlines() == expected


def same_format_trial(rows, images):
    assert len(rows) == 18
    assert rows[0] == {"images": list(images)}
    assert set(rows[8]) == {"migration"}
    browser_records.retained_format(rows[8]["migration"])
    assert set(rows[11]) == {"migrationReplays"}
    check_layers(
        rows[11]["migrationReplays"],
        same_implementation=images in same_implementation_pairs,
        preparation_only=images in preparation_pairs,
    )
    # Boundaries run on the new image, after checking the source records.
    runner_stages(rows[1:3] + rows[12:14] + rows[3:8] + rows[9:11] + rows[14:])
    assert rows[3].keys() == {"overload"} and rows[12].keys() == {"boundaries"}
    assert rows[1]["initialBytes"] <= 10 * 2**20
    assert rows[6]["verification"].keys() == rows[10]["updatedReadback"].keys()
    for label, ceiling in [
        ("ready", 5),
        ("replacement1", 1800),
        ("replacement2", 1800),
        ("backupSeconds", 600),
        ("rollbackSeconds", 1800),
    ]:
        values = [row[label] for row in rows if label in row]
        assert len(values) == 1 and browser_records.positive(values[0]) <= ceiling
    assert period(rows)["lifetimes"] == 4


def pair_faults(rows, images):
    changes = [
        lambda r: r[0]["images"].reverse(),
        lambda r: r[0]["images"].__setitem__(1, images[0]),
        lambda r: r[8]["migration"].update(applied=True),
        lambda r: r[8]["migration"].update(verifiedBytes=False),
        lambda r: r[8]["migration"].update(retainedSchema=1),
        lambda r: r[8]["migration"].update(seconds=0),
        lambda r: r[11]["migrationReplays"]["A"].update(retained=26),
        lambda r: r[11]["migrationReplays"]["B"].update(first="method"),
        lambda r: r[11]["migrationReplays"]["C"].update(repeat="different"),
        lambda r: r[11]["migrationReplays"]["C"].update(seconds=float("nan")),
        lambda r: r[9].update(backupSeconds=601),
        lambda r: r.pop(13),
        lambda r: r.insert(4, r[4]),
    ]
    if images in preparation_pairs:
        changes.append(
            lambda r: r[11]["migrationReplays"]["B"].update(
                changedImplementations=[],
                retained=27,
                first="environment",
                differences=["environment"],
            )
        )
        changes.append(lambda r: r[11]["migrationReplays"]["B"]["differences"].reverse())
    if images in same_implementation_pairs or images in preparation_pairs:
        # These cases have no changed implementations on C.
        changes.append(lambda r: r[11]["migrationReplays"]["B"]["differences"].insert(0, "method"))
        changes.append(
            lambda r: r[11]["migrationReplays"]["C"]["changedImplementations"].append("parser")
        )
        changes.append(
            lambda r: r[11]["migrationReplays"]["B"].update(
                changedImplementations=["method", "parser", "transform"],
                retained=24,
                first="parser",
                differences=["parser", "transform", "method", "environment"],
            )
        )
    else:
        changes.append(lambda r: r[11]["migrationReplays"]["B"]["differences"].reverse())
        changes.append(lambda r: r[11]["migrationReplays"]["C"]["changedImplementations"].pop())
    for change in changes:
        bad = deepcopy(rows)
        change(bad)
        try:
            same_format_trial(bad, images)
        except AssertionError:
            continue
        raise AssertionError("Altered recovery evidence accepted")
    print("Same-format replacement verified and", len(changes), "alterations rejected")


def check_recovery(directory):
    confirm_workers()
    observed = []
    for service in sorted(directory.glob("hosted-current-*.jsonl")):
        revision = service.stem.split("-")[-1]
        assert re.fullmatch("[0-9a-f]{7,40}", revision)
        for before, after in (("hosted-current-", "browser-current-"), ("hosted-", "browser-upgrade-")):
            s = host_trial(directory / (before + revision + ".jsonl"))
            b = host_trial(directory / (after + revision + ".jsonl"), browser=True)
            assert s["memoryMeasured"] and s["initialBytes"] <= 10 * 2**20
            assert s["ready"] <= 5 and s["recovered"]["revalidated"] == 4
            if "dimensions" in s:
                assert s["dimensions"] == dict(
                    designColumns=32, matrixColumns=16, vectorRows=150000, vectorCells=1000000
                )
            assert s["overload"]["duplicates"] == 20 and s["overload"]["ack"] <= 1
            assert s["overload"]["stopped"] <= 2
            assert s["overload"]["capacity"] == {"active": 1, "queued": 4, "slotsUsed": 1}
            assert s["boundaries"] == {"designRows": 125000, "cells": 1000000, "sourceWidth": 128}
            assert all(
                s[k] > 0 for k in ("backupBytes", "replacement1", "replacement2", "rollbackSeconds")
            )
            assert set(s["studies"]) == set(s["replays"]) == {"A", "B", "C"}
            if before == "hosted-" and revision in unchanged_schema:
                records = [
                    json.loads(line)
                    for line in (directory / (before + revision + ".jsonl")).read_bytes().splitlines()
                ]
                images = unchanged_schema[revision]
                same_format_trial(records, images)
                pair_faults(records, images)
                browser_records.retained_format(b["migration"])
            elif before == "hosted-":
                assert s["migration"]["applied"] and b["migration"]["applied"]
                check_replacements(s["migrationReplays"], revision)
            elif revision in unchanged_schema:
                runner_stages([json.loads(line) for line in service.read_bytes().splitlines()])
            for step in ("browser", "replay"):
                runs = b[step]["runs"]
                assert b[step]["errors"] == [] and len(runs) == 3
                for item, name, counts in zip(
                    runs, "ABC", ((7, 6, 5), (10, 9, 7), (120000,) * 3), strict=True
                ):
                    assert item["core"] == s["studies"][name]["core"]
                    assert re.fullmatch("[0-9a-f]{64}", item["core"])
                    assert item["counts"] == dict(zip(("total", "selected", "used"), counts, strict=True))
                    if step == "replay":
                        assert item["state"] == "exact match"
        observed.append(revision)
    assert observed
    return observed


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    hosts = check_runner(Path("docs/evidence"))
    hosts.update(check_continuity(Path("docs/evidence")))
    observed = check_recovery(Path("docs/evidence"))
    assert unchanged_schema.keys() <= set(observed)
    browser_records.review(Path("docs/evidence"), observed, matching=unchanged_schema.keys())
    transfers = review(Path("docs/evidence"))
    data = Path("docs/acceptance.md").read_text()
    rows = register(data)
    current = register(Path("docs/status.md").read_text())
    assert current["Recomputation between systems"][0] in transfers
    assert current["HP6 small service"][0] in observed
    assert current["HP5 physical reserve"][0] == check_reserve(Path("docs/evidence"))
    assert verify_pair(Path("docs/evidence"), administration) in observed
    assert verify_pair(Path("docs/evidence"), administration, annotations=True) in observed
    assert current["One GiB administration"][0] in check_admin(Path("docs/evidence"))
    for area in (
        "Motion and exact summaries",
        "Tukey and Kramer",
        "Games–Howell",
        "Offline transfer",
        "Scientific approval",
        "Security and rights approval",
        "Reference machines",
        "Signed build and release",
    ):
        assert area in current, area
    for gate in range(1, 7):
        assert any(label.startswith(f"HP{gate} ") for label in current), gate
    for bad in ("pending", "", "assumed", "almost passed"):
        try:
            register(data.replace("| passed |", f"| {bad} |", 1))
        except AssertionError:
            continue
        raise AssertionError("Ambiguous result accepted")
    full = subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"]).strip() == b"false"
    check_captures(Path("docs/evidence"), full=full)
    check_first_results(Path("docs/evidence"), full=full)
    guest_receipts(Path("docs/evidence"))
    check_spills(Path("docs/evidence"), full=full)
    if full:
        commits = subprocess.check_output(["git", "rev-list", "HEAD"]).decode().splitlines()
        assert set(transfers.values()) | hosts <= set(commits)
        for revision in {rev for rev, _ in (*rows.values(), *current.values())}:
            assert sum(c.startswith(revision) for c in commits) == 1, revision
    print("Current checks by status", dict(Counter(status for _, status in current.values())))
    print("Historical experiments by status", dict(Counter(status for _, status in rows.values())))
