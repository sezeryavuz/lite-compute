"""Check the disconnected service's reduced report without Docker or network access."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import struct
import sys
from copy import deepcopy
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "tests/performance"))

import host_client
from study_dispatch import capture, checked, studies, targets

# The prior estimates have independently checked coefficients and residuals.
# Keep the synthetic job's library observation distinct from those references.
archive = json.loads((root / "docs/evidence/solver-c98e63b.json").read_bytes())
examples = (("Haswell", "alternate"), ("SkylakeX", "observed"))
canary = "synthetic-private-canary"
refusals = 0


def rejected(fn, *args, replay=False):
    global refusals
    try:
        fn(*args)
    except (ValueError, AssertionError) as err:
        assert isinstance(err, AssertionError) == replay
        assert canary not in str(err)
        refusals += 1
    else:
        raise AssertionError("Invalid observation accepted")


def fixture(name="Haswell", origin="alternate"):
    saved = archive[origin]
    items, runs = {}, {}
    for k in "ABC":
        hashes = dict(core=saved[k]["core"], extra=canary)
        env = dict(
            os="linux", arch="amd64", runtime=dict(blas="OpenBLAS", lapack="OpenBLAS"), private=canary
        )
        r = runs[k] = dict(environment=env, result=dict(hashes=hashes))
        items[k] = dict(elapsed=1.75, fit=0.6, version=k, run=k, hashes=hashes, private=canary)
        if k != "A":
            env["blasTargets"] = [name, name]
        if k == "C":
            bits = saved[k]["estimateBits"]["estimates/qrDifference"]
            r["result"]["estimates"] = dict(qrDifference=struct.unpack(">d", bytes.fromhex(bits))[0])
        observed = capture(k, r)
        if observed is not None:
            items[k]["numerics"] = observed
    return items, runs


class Client:
    def __init__(self, runs):
        self.saved = runs
        self.fresh = deepcopy(runs)
        self.replays = []

    def get(self, path):
        _, kind, key = path.split("/")
        return key if kind == "versions" else self.saved[key]

    def export(self, run):
        return run

    def replay(self, key, run):
        assert self.saved[key] == run
        self.replays.append(key)
        return self.fresh[key]


def positive():
    doc = json.loads((root / "web/openapi.json").read_bytes())
    assert targets == doc["components"]["schemas"]["BLASTargets"]["x-litecompute-targets"]
    for name, source in examples:
        items, runs = fixture(name, source)
        report = studies(items)
        assert canary not in json.dumps(report)
        for k in "ABC":
            row = report[k]
            assert row["core"] == archive[source][k]["core"]
            assert row["elapsed"] == 1.75 and row["fit"] == 0.6
            if k == "A":
                assert "numerics" not in row
            else:
                record = dict(arch="amd64", targets=[name, name])
                if k == "C":
                    record["solverBits"] = archive[source][k]["estimateBits"]["estimates/qrDifference"]
                assert row["numerics"] == record
        c = Client(runs)
        assert set(host_client.check(c, items, True)) == set("ABC")
        assert c.replays == list("ABC")
        runs["B"]["environment"]["blasTargets"].clear()
        items["C"]["numerics"]["targets"].clear()
        assert items["B"]["numerics"]["targets"] == [name, name]
        assert report["C"]["numerics"]["targets"] == [name, name]
    for arch, names in targets.items():
        for pair in ([], names[:2], names[-2:][::-1]):
            record = dict(arch=arch, targets=pair)
            assert checked("B", record) == record
    # An absent field on an old worker differs from an explicitly unknown pair.
    items, runs = fixture()
    for k in "BC":
        del items[k]["numerics"]
        del runs[k]["environment"]["blasTargets"]
        assert capture(k, runs[k]) is None
    assert all("numerics" not in r for r in studies(items, allow_legacy=True).values())
    rejected(studies, items)
    for k in "BC":
        runs[k]["environment"]["blasTargets"] = []
        items[k]["numerics"] = capture(k, runs[k])
    assert studies(items)["C"]["numerics"]["targets"] == []
    # Never choose a name from a numerical value or label one worker by its peer.
    runs["C"]["environment"]["blasTargets"] = ["SkylakeX", "Haswell"]
    assert capture("C", runs["C"])["targets"] == ["SkylakeX", "Haswell"]
    for x in (0, 1e-12):
        runs["C"]["result"]["estimates"]["qrDifference"] = x
        assert capture("C", runs["C"])["solverBits"] == struct.pack(">d", x).hex()


def negatives():
    items, runs = fixture()
    b, c = [items[k]["numerics"] for k in "BC"]
    rejected(checked, "A", b)
    rejected(checked, "B", c)
    rejected(checked, "C", b)
    rejected(checked, "C", dict(c, extra=canary))
    for labels in (
        None,
        False,
        "Haswell",
        [True, "Haswell"],
        ["Haswell"],
        ["Zen"] * 3,
        ["Haswell", "ARMV8"],
        [canary] * 2,
        ["haswell"] * 2,
        ["Zen", {}],
    ):
        rejected(checked, "B", dict(b, targets=labels))
    for arch in ("x86_64", False, "arm64", canary):
        rejected(checked, "B", dict(b, arch=arch))
    for field in ("blas", "lapack"):
        changed = deepcopy(runs["B"])
        changed["environment"]["runtime"][field] = canary
        rejected(capture, "B", changed)
    rejected(capture, "A", runs["B"])
    rejected(capture, "D", runs["B"])
    for value in (False, canary, -0.01, math.nextafter(1e-12, math.inf), math.inf, math.nan):
        changed = deepcopy(runs["C"])
        changed["result"]["estimates"]["qrDifference"] = value
        rejected(capture, "C", changed)
        if type(value) is float:
            rejected(checked, "C", dict(c, solverBits=struct.pack(">d", value).hex()))
    for bits in (None, "0" * 15, "F" * 16, "0" * 17, canary, False):
        rejected(checked, "C", dict(c, solverBits=bits))
    for change in (
        lambda s: s.pop("A"),
        lambda s: s.update(private=canary),
        lambda s: s["A"].update(numerics=b),
        lambda s: s["B"].pop("numerics"),
        lambda s: s["C"]["numerics"].update(arch="arm64", targets=["ARMV8"] * 2),
        lambda s: s["B"]["hashes"].update(core=canary),
        lambda s: s["A"]["hashes"].update(core="f" * 63),
        lambda s: s["C"].update(fit=2),
        lambda s: s["B"].update(fit=True),
        lambda s: s["B"].update(elapsed=canary),
        lambda s: s["A"].update(fit=0),
        lambda s: s["A"].update(elapsed=math.nan),
        lambda s: s["C"].update(elapsed=math.inf),
    ):
        changed = deepcopy(items)
        change(changed)
        rejected(studies, changed)
    for origin in ("saved", "fresh"):
        for change in (
            lambda s: s["A"]["environment"].update(blasTargets=[]),
            lambda s: s["B"]["environment"].update(blasTargets=["Zen"] * 2),
            lambda s: s["C"]["environment"].pop("blasTargets"),
            lambda s: s["C"]["result"]["estimates"].update(qrDifference=1e-14),
        ):
            client = Client(deepcopy(runs))
            change(getattr(client, origin))
            if "blasTargets" in getattr(client, origin)["A"]["environment"]:
                rejected(host_client.check, client, items, True)
            else:
                rejected(host_client.check, client, items, True, replay=True)


if __name__ == "__main__":
    positive()
    negatives()
    print("Container study summaries and replays checked,", refusals, "alterations rejected")
