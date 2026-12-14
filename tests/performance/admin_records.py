"""Reconstruct each digest set for the Apple silicon update and rollback."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from copy import deepcopy

from browser_records import positive, size
from study_identity import checksum, mac_layers
from update_pair import check_layers

prior = "ba396c77571297cdbe33b1dfb0bee87b22c7e379"
candidate = "6b939a1c30a74189d03590ba34ca4bcf08934467"
binaries = [
    "ccaf16d5f64d5bc409ef09df8d00643a1981bcc7903c08ec644968d56d5fe7b5",
    "3563dea8d645ee98ae04d58bc77ca8ee42a6e1b09a2db43ec69eaeda6bdbc3a3",
]
original = "c8763bef2a653fc8d5702490da6b10a1268c6cca3551515d0462af33716182c5"


annotation_prior = "5cd82433b4cb29a7850dba7eaaffa7173e0f55e5"
annotation_candidate = "06b88314580e01d53b50bef65be5450a18350af2"
annotation_binaries = [
    "5d22455c2b05e04fc5133dd6893859b5e59a152fa3b49620ffc5277c46b0dc6b",
    "2d93c7b80a908f336fdf0559e5f2d02b13323bba6ac7ad177be78ffbb379bd68",
]
annotation_environment = "4cccbc153273c5cd7e37eefe6cdfc7be955e2ba03fe71808084a4e00791083c2"


def inspect_record(row, intervals, *, annotations=False):
    old, new, times, observed = intervals(row)
    if annotations:
        assert old == annotation_prior and new == annotation_candidate
        assert row["binaries"] == annotation_binaries
        expected_environment = annotation_environment
    else:
        assert old == prior and new == candidate and row["binaries"] == binaries
        expected_environment = original
    assert size(row["free"]) >= 6 << 30
    assert size(row["sourceBytes"]) == 1 << 30 and size(row["versionChecks"]) == 11
    assert size(row["snapshotBytes"]) >= row["verifiedBytes"]
    assert size(row["processHighWater"]) and positive(row["cpuSeconds"])
    peak = row["peak"]
    assert set(peak) == {"rss", "worker", "total", "staging", "scratch", "spill"}
    for key, value in peak.items():
        if key == "spill":
            # Backup trials sample allocated blocks. There is no forced spill here.
            assert type(value) is int and 0 <= value <= size(peak["scratch"])
        else:
            size(value)
    assert peak["total"] >= peak["staging"] and peak["rss"] >= peak["worker"]
    assert set(row["restoredReplays"]) == set(row["layers"]) == set("ABC")
    check_layers(row["updatedReplays"], preparation_only=annotations)
    for name in "ABC":
        observed += row["updatedReplays"][name]["seconds"]
        first = mac_layers(name, prior_lines=not annotations, prior_annotations=annotations)
        last = mac_layers(name, prior_ranks=not annotations)
        assert row["layers"][name] == [checksum(first), checksum(last)]
        restore = row["restoredReplays"][name]
        assert restore["fields"] == len(first) == len(last) == 27
        assert restore["digest"] == checksum(first)
        assert restore["core"] == first["core"] == last["core"]
        assert restore["diagnostic"] == first["diagnostics"] == last["diagnostics"]
        assert restore["environments"] == [expected_environment, expected_environment]
        assert restore["environmentChanged"] is False
        observed += positive(restore["transferSeconds"]) + positive(restore["localSeconds"])
    # Times use six places, except the three update replays at five.
    assert observed <= times["updateAndRollback"] + 0.00002


def verify_pair(directory, intervals, *, annotations=False):
    revision = annotation_candidate if annotations else candidate
    data = (directory / f"upgrade-{revision[:7]}.json").read_bytes()
    digest = (
        "6fe9192e6cb170ff45e8118196cd53f7041d605d84a423581ba60e53cbaf8c3d"
        if annotations
        else "854e52edf67e3ae6b3f2805a9cf69a59ae8c82469e1a6264b11ed5b44cb1e2c7"
    )
    assert hashlib.sha256(data).hexdigest() == digest
    row = json.loads(data)
    inspect_record(row, intervals, annotations=annotations)
    changes = [
        lambda r: r.update(candidate=prior),
        lambda r: r.update(prior="0" * 40),
        lambda r: r["binaries"].reverse(),
        lambda r: r.update(migrated=True),
        lambda r: r.update(sourceBytes=(1 << 30) - 1),
        lambda r: r.update(free=(6 << 30) - 1),
        lambda r: r.update(snapshotBytes=r["verifiedBytes"] - 1),
        lambda r: r.update(versionChecks=10),
        lambda r: r.update(withdrawalPreserved=False),
        lambda r: r["peak"].update(worker=True),
        lambda r: r["layers"]["B"].reverse(),
        lambda r: r["layers"]["C"].pop(),
        lambda r: r["layers"]["A"].__setitem__(0, "0" * 64),
        lambda r: r["updatedReplays"]["B"].update(first="method"),
        lambda r: r["updatedReplays"]["C"].update(retained=24),
        lambda r: r["updatedReplays"]["A"].update(repeat="incomplete"),
        lambda r: r["restoredReplays"]["B"].update(digest=r["layers"]["B"][1]),
        lambda r: r["restoredReplays"]["A"].update(environmentChanged=True),
        lambda r: r["restoredReplays"]["C"].update(environments=["0" * 64] * 2),
        lambda r: r["restoredReplays"]["B"].update(fields=26),
        lambda r: r["restoredReplays"]["A"].update(core="0" * 64),
        lambda r: r["restoredReplays"]["C"].update(diagnostic="f" * 64),
        lambda r: r["restoredReplays"]["A"].update(localSeconds=float("nan")),
        lambda r: r["seconds"].update(backupAndChecks=601),
        lambda r: r["seconds"].update(updateAndRollback=1801),
        lambda r: r["seconds"].update(updateAndRollback=r["seconds"]["updateToReady"]),
    ]
    if annotations:
        changes.extend(
            [
                lambda r: r["updatedReplays"]["B"].update(
                    first="environment",
                    retained=27,
                    changedImplementations=[],
                    differences=["environment"],
                ),
                lambda r: r["updatedReplays"]["C"].update(
                    first="parser",
                    retained=25,
                    changedImplementations=["method", "parser"],
                    differences=["parser", "method", "environment"],
                ),
                lambda r: r["restoredReplays"]["A"].update(environments=[original, original]),
                lambda r: r["peak"].update(spill=False),
                lambda r: r["peak"].update(spill=-1),
                lambda r: r["peak"].pop("spill"),
                lambda r: r["peak"].update(spill=r["peak"]["scratch"] + 1),
                lambda r: r["peak"].update(scratch=0),
            ]
        )
    for mutate in changes:
        bad = deepcopy(row)
        mutate(bad)
        try:
            inspect_record(bad, intervals, annotations=annotations)
        except AssertionError:
            continue
        raise AssertionError("Altered update record accepted")
    print(revision[:7], "paired update with 1 GiB and", len(changes), "alterations checked")
    return revision[:7]
