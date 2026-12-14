"""Verify Linux container observations, including a failed exact comparison."""

# SPDX-License-Identifier: Apache-2.0
import contextlib
import hashlib
import io
import json
import re
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence import core_differences, runner_measurement
from runner_observations import directory, stored
from solver_observations import inspect
from study_dispatch import checked

revision = "4d0ffe1963fbf5e02f85feb3d92bea9749675522"
merge = "15efb1bb137d2e52a025c838f07a8d4527bf79bc"
tree = "da3757ef6c8ecfe6122bcd8f725b6db6a5edc5c6"
sha = "163cafa65c7cd138e43b9db5717c50cba91514253df87959a4ca0e40d1b8fe4b"
identities = (
    (49286615732, 151642850532, revision, "SkylakeX", "observed"),
    (49286624038, 151642877289, merge, "SkylakeX", "observed"),
    (49286641441, 151642935722, merge, "Haswell", "alternate"),
)


def reference():
    # Reconstruct the earlier cores and recheck the two paired solver
    # traces against independent coefficients before using their bits.
    prior = json.loads((directory / "solver-c98e63b.json").read_bytes())
    series = [json.loads(s) for s in (directory / "runner-c98e63b.jsonl").read_bytes().splitlines()]
    earlier = json.loads((directory / "deltas-6529b00.json").read_bytes())["observations"]
    previous = {k: json.loads(stored(k)["result.json"]) for k in "ABC"}
    inspect(prior, series, previous, earlier)
    return prior


def verify(rows, prior):
    installed, images, summaries = {}, set(), []
    for job, identity in zip(rows, identities, strict=True):
        run, id_, checkout, target, label = identity
        assert (job["run"], job["job"], job["checkout"]) == (run, id_, checkout)
        assert (job["tree"], job["revision"]) == (tree, revision)
        assert job["image"] == job["primary"]["image"]
        for field in ("primary", "offline"):
            package = job[field]
            assert package["entries"] == 2225 and package["installedBytes"] == 302558620
            assert 0 < package["compressedSaveBytes"] <= 300 << 20
            assert all(
                re.fullmatch("[0-9a-f]{64}", package[k]) for k in ("executable", "inventory", "image")
            )
            images.add(package["image"])
            pair = package["inventory"], package["executable"]
            assert installed.setdefault(checkout, pair) == pair
        summary = runner_measurement(job)
        summaries.append(summary)
        for name, study in summary["studies"].items():
            saved = prior[label][name]
            assert study["core"] == saved["core"]
            if name == "A":
                assert set(study) == {"core", "elapsed", "fit"}
                continue
            assert set(study) == {"core", "elapsed", "fit", "numerics"}
            observed = checked(name, study["numerics"])
            assert observed["targets"] == [target, target]
            assert observed["arch"] == "amd64"
            if name == "C":
                assert observed["solverBits"] == saved["estimateBits"]["estimates/qrDifference"]
    assert len(images) == 6 and len(set(installed.values())) == 2
    # The two PR jobs share one checkout, binary and installed inventory.
    # An exact comparison still fails on the last Factorial result.
    assert core_differences(summaries) == {(2, "C")}


def main():
    data = (directory / "dispatch-4d0ffe1.jsonl").read_bytes()
    assert hashlib.sha256(data).hexdigest() == sha
    records = [json.loads(line) for line in data.splitlines()]
    prior = reference()
    verify(records, prior)

    def obs(rows, position):
        return rows[position]["observations"]

    def studies(rows, position):
        return obs(rows, position)[1]["studies"]

    def number(rows, position):
        return studies(rows, position)["C"]["numerics"]

    faults = (
        lambda r: r.reverse(),
        lambda r: r[1].update(checkout=revision),
        lambda r: r[2].update(tree="a" * 40),
        lambda r: r[2].update(job=r[0]["job"]),
        lambda r: r[1].update(primary=r[1]["offline"]),
        lambda r: r[1]["offline"].update(inventory=r[0]["offline"]["inventory"]),
        lambda r: r[2]["primary"].update(executable="0" * 64),
        lambda r: r[0]["offline"].update(compressedSaveBytes=(300 << 20) + 1),
        lambda r: obs(r, 1)[5]["resources"].update(cgroupPeak=2**30 + 1),
        lambda r: obs(r, 1)[6]["recovered"].update(revalidated=3),
        lambda r: obs(r, 2)[10]["updatedReadback"].pop("B"),
        lambda r: obs(r, 0)[12]["replays"].update(C=0),
        lambda r: obs(r, 1)[14].update(status="cancelled"),
        lambda r: studies(r, 2).update(C=studies(r, 1)["C"]),
        lambda r: studies(r, 2)["C"].update(core=studies(r, 1)["C"]["core"]),
        lambda r: studies(r, 0)["A"].update(numerics=number(r, 0)),
        lambda r: studies(r, 1)["B"]["numerics"].update(targets=["Haswell"] * 2),
        lambda r: studies(r, 1)["B"].pop("numerics"),
        lambda r: number(r, 0).update(solverBits=number(r, 2)["solverBits"]),
        lambda r: number(r, 2).update(targets=[]),
        lambda r: number(r, 2).update(targets=["Haswell", "SkylakeX"]),
        lambda r: number(r, 0).update(arch="arm64"),
        lambda r: number(r, 1).update(solverBits="7ff8000000000000"),
        lambda r: number(r, 1).update(extra="synthetic"),
    )
    for fault in faults:
        copy = deepcopy(records)
        fault(copy)
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                verify(copy, prior)
        except (ValueError, AssertionError):
            continue
        raise AssertionError("Changed container record accepted")
    print(
        "Three container reports, two solver values, one unequal core and",
        len(faults),
        "alterations checked",
    )


if __name__ == "__main__":
    main()
