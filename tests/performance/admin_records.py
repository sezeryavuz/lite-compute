"""Reconstruct each digest set for the Apple silicon update and rollback."""

# SPDX-License-Identifier: Apache-2.0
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


def inspect_record(row, intervals):
    old, new, times, observed = intervals(row)
    assert old == prior and new == candidate and row["binaries"] == binaries
    assert size(row["free"]) >= 6 << 30
    assert size(row["sourceBytes"]) == 1 << 30 and size(row["versionChecks"]) == 11
    assert size(row["snapshotBytes"]) >= row["verifiedBytes"]
    assert size(row["processHighWater"]) and positive(row["cpuSeconds"])
    peak = row["peak"]
    assert set(peak) == {"rss", "worker", "total", "staging", "scratch", "spill"}
    for value in peak.values():
        size(value)
    assert peak["total"] >= peak["staging"] and peak["rss"] >= peak["worker"]
    assert set(row["restoredReplays"]) == set(row["layers"]) == set("ABC")
    check_layers(row["updatedReplays"])
    for name in "ABC":
        observed += row["updatedReplays"][name]["seconds"]
        first = mac_layers(name, prior_lines=True)
        last = mac_layers(name, prior_ranks=True)
        assert row["layers"][name] == [checksum(first), checksum(last)]
        restore = row["restoredReplays"][name]
        assert restore["fields"] == len(first) == len(last) == 27
        assert restore["digest"] == checksum(first)
        assert restore["core"] == first["core"] == last["core"]
        assert restore["diagnostic"] == first["diagnostics"] == last["diagnostics"]
        assert restore["environments"] == [original, original]
        assert restore["environmentChanged"] is False
        observed += positive(restore["transferSeconds"]) + positive(restore["localSeconds"])
    # Times use six places, except the three update replays at five.
    assert observed <= times["updateAndRollback"] + 0.00002


def verify_pair(directory, intervals):
    row = json.loads((directory / f"upgrade-{candidate[:7]}.json").read_bytes())
    inspect_record(row, intervals)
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
    for mutate in changes:
        bad = deepcopy(row)
        mutate(bad)
        try:
            inspect_record(bad, intervals)
        except AssertionError:
            continue
        raise AssertionError("Altered update record accepted")
    print(candidate[:7], "paired update with 1 GiB and", len(changes), "alterations checked")
    return candidate[:7]
