"""Verify synthetic Linux diagnostics without deriving a library name from a result."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import re
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runner_observations import directory, stored
from solver_observations import inspect as verify_prior
from solver_observations import inspect_trace

revision = "931f417ffe70b438afb5fe7d21b88224e74342bf"
merge = "016845a25d68cc4ef0b8ad456c0f57be7becd843"
tree = "7ff194193ec45f44a3da5cd9ea9b84c4b00a4bfb"
jobs = [
    [49229591231, 151450115962, 151450116071, 151450116030],
    [49229594976, 151450128143, 151450128585, 151450128810],
    [49229606527, 151450165680, 151450165898, 151450166076],
]
INSTALLED = 302432860
CLIENTS = ["SkylakeX", "SkylakeX", "Haswell"]
CORES = ["observed", "alternate", "alternate"]
TRACES = [[("auto", "SkylakeX"), ("Haswell", "Haswell")]] * 3
samples = {"Haswell": "alternate", "SkylakeX": "observed"}


def digest(value):
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(payload).hexdigest()


def check(record, prior):
    assert (record["revision"], record["tree"], record["merge"]) == (revision, tree, merge)
    builds = {}
    observed = {}
    images = set()
    for i, (job, ids) in enumerate(zip(record["jobs"], jobs, strict=True)):
        assert [job[k] for k in ("run", "client", "quality", "container")] == ids
        checkout = job["checkout"]
        assert checkout == (merge if i else revision)
        for label in ("primary", "offline"):
            package = job[label]
            assert package["entries"] == 2225 and package["installedBytes"] == INSTALLED
            assert 0 < package["compressedSaveBytes"] <= 300 << 20
            assert all(
                re.fullmatch("[0-9a-f]{64}", package[k]) for k in ("executable", "inventory", "image")
            )
            assert package["image"] not in images
            images.add(package["image"])
            identity = package["inventory"], package["executable"]
            assert builds.setdefault(checkout, identity) == identity
        # Only the three synthetic jobs provide worker labels. The Docker
        # comparison independently observed core digests on different hosts.
        assert set(job["studies"]) == set(job["hosted"]) == set("ABC")
        name = CLIENTS[i]
        assert job["runtimeCheck"] == [name, name]
        for k, current in job["studies"].items():
            template = deepcopy(prior[samples[name]][k])
            if k != "A":
                template["configuration"]["blasTargets"] = [name, name]
            if k == "B":
                # The Assay preparation changed. All typed values and
                # diagnostic rows are compared to the historical export.
                template["layers"] = sorted(template["layers"] + ["transform"])
            assert current["configuration"] == template["configuration"]
            assert current["core"] == template["core"]
            assert current["digest"] == digest(template)
            assert job["hosted"][k] == prior[CORES[i]][k]["core"]
        bits = job["studies"]["C"]["solverBits"]
        assert bits == template_bits(prior, name)
        for trace, (request, reported) in zip(job["traces"], TRACES[i], strict=True):
            assert trace["request"] == request and trace["reported"] == [reported, reported]
            matched = False
            for old in prior["jobs"]:
                for raw in old["trace"]:
                    if raw["reported"] == trace["reported"]:
                        matched = True
                        replay = dict(raw, request=request)
                        assert digest(replay) == trace["digest"]
                        delta = inspect_trace(replay, request, reported)
                        assert observed.setdefault(reported, delta) == delta
            assert matched
    assert len(images) == 6 and len(set(builds.values())) == 2
    for target in CLIENTS:
        assert observed[target] == template_bits(prior, target)


def template_bits(prior, name):
    return prior[samples[name]]["C"]["estimateBits"]["estimates/qrDifference"]


def verify():
    prior = json.loads((directory / "solver-c98e63b.json").read_bytes())
    series = [json.loads(s) for s in (directory / "runner-c98e63b.jsonl").read_bytes().splitlines()]
    earlier = json.loads((directory / "deltas-6529b00.json").read_bytes())["observations"]
    previous = {k: json.loads(stored(k)["result.json"]) for k in "ABC"}
    verify_prior(prior, series, previous, earlier)
    report = json.loads((directory / "targets-931f417.json").read_bytes())
    check(report, prior)
    faults = (
        lambda r: r["jobs"][2].update(studies=r["jobs"][1]["studies"]),
        lambda r: r["jobs"][1].update(hosted=r["jobs"][0]["hosted"]),
        lambda r: r["jobs"][1].update(offline=r["jobs"][1]["primary"]),
        lambda r: r["jobs"][0]["studies"]["C"]["configuration"].update(
            blasTargets=["Haswell", "Haswell"]
        ),
        lambda r: r["jobs"][1]["traces"][0].update(reported=["Haswell", "Haswell"]),
        lambda r: r["jobs"][0].update(runtimeCheck=["Haswell", "Haswell"]),
        lambda r: r["jobs"][2]["traces"].pop(),
        lambda r: r.update(tree="0" * 40),
        lambda r: r["jobs"].pop(),
        lambda r: r["jobs"][1].update(checkout=revision),
        lambda r: r["jobs"][0].update(client=r["jobs"][1]["client"]),
        lambda r: r["jobs"][0]["runtimeCheck"].pop(),
        lambda r: r["jobs"][1]["studies"]["B"]["configuration"]["blasTargets"].pop(),
        lambda r: r["jobs"][2]["studies"]["A"]["configuration"].update(blasTargets=[]),
        lambda r: r["jobs"][2]["studies"]["C"].update(solverBits="0" * 16),
        lambda r: r["jobs"][0]["studies"]["B"].update(digest="0" * 64),
        lambda r: r["jobs"][1]["hosted"].update(C="0" * 64),
        lambda r: r["jobs"][0]["traces"][0].update(request="override"),
        lambda r: r["jobs"][2]["traces"][0].update(digest="f" * 64),
        lambda r: r["jobs"][1]["offline"].update(inventory="a" * 64),
        lambda r: r["jobs"][0]["primary"].update(compressedSaveBytes=(300 << 20) + 1),
    )
    for change in faults:
        damaged = deepcopy(report)
        change(damaged)
        try:
            check(damaged, prior)
        except (AssertionError, ValueError):
            continue
        raise AssertionError("Altered observation accepted")
    # The stored projection is fixed separately from the consistency checks.
    assert digest(report) == "000588872f3a7085c2e3a8fa6e37f7d6692a550d97616a2e81532ba2ec082373"
    print("Three clients, six image builds and", len(faults), "faults checked")


if __name__ == "__main__":
    verify()
