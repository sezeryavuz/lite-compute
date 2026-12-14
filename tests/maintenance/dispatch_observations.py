"""Verify Linux container observations, including a failed exact comparison."""

# SPDX-License-Identifier: Apache-2.0
import contextlib
import hashlib
import io
import json
import re
import sys
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence import core_differences, runner_measurement
from runner_observations import directory, stored
from solver_observations import inspect
from study_dispatch import checked


@dataclass(frozen=True)
class Trial:
    revision: str
    merge: str
    tree: str
    sha: str
    installed_bytes: int
    jobs: tuple[tuple[int, int, str, str], ...]


trials = (
    Trial(
        "4d0ffe1963fbf5e02f85feb3d92bea9749675522",
        "15efb1bb137d2e52a025c838f07a8d4527bf79bc",
        "da3757ef6c8ecfe6122bcd8f725b6db6a5edc5c6",
        "163cafa65c7cd138e43b9db5717c50cba91514253df87959a4ca0e40d1b8fe4b",
        302558620,
        (
            (49286615732, 151642850532, "SkylakeX", "observed"),
            (49286624038, 151642877289, "SkylakeX", "observed"),
            (49286641441, 151642935722, "Haswell", "alternate"),
        ),
    ),
    Trial(
        "18bbfb5cba6d41eb11adca3d19991e832288ab9f",
        "41d99c5ecfafa0e0f82c71a04df33941befd5420",
        "3b171987606212a63153230b9fc0cac92098875a",
        "aa3a31b1cc893adde87641a1d2ecc483218f4732af878b16aa67568020854c41",
        302603676,
        (
            (49299294005, 151687000084, "SkylakeX", "observed"),
            (49299306012, 151687042990, "SkylakeX", "observed"),
            (49299318245, 151687086454, "SkylakeX", "observed"),
        ),
    ),
    Trial(
        "f89b778ad2db31765689aecc9f948ae85cdd2b9c",
        "6b4cdef1f93d9e75e623f7bb108cd46fb2289763",
        "a47bd3ca535711f24575ceeb3c0b349b5344923c",
        "4ba7c8c75c9813cf6e85d460a9154f292377a66921f992596886c1cdce8fe346",
        302698636,
        (
            (49325525688, 151780189689, "SkylakeX", "observed"),
            (49325532551, 151780211687, "SkylakeX", "observed"),
            (49325635085, 151780574843, "Haswell", "alternate"),
        ),
    ),
    Trial(
        "723be15e57fd389b60b3c48611126fa7567ba9ed",
        "e1c8ed0f605545cabaaa31da79e42298a39184bf",
        "7e67ec9fa6d1f919f23473c0c640a54967c9cfb3",
        "ecd38faf6159620b4cd53e877a7f65b15803faaaa81c414801654425547c728a",
        302735500,
        (
            (49339860978, 151831806125, "SkylakeX", "observed"),
            (49339865937, 151831824505, "SkylakeX", "observed"),
            (49339940567, 151832096623, "SkylakeX", "observed"),
        ),
    ),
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


def verify(rows, prior, trial):
    installed, images, summaries = {}, set(), []
    for i, (job, identity) in enumerate(zip(rows, trial.jobs, strict=True)):
        run, id_, target, label = identity
        checkout = trial.revision if i == 0 else trial.merge
        assert (job["run"], job["job"], job["checkout"]) == (run, id_, checkout)
        assert (job["tree"], job["revision"]) == (trial.tree, trial.revision)
        assert job["image"] == job["primary"]["image"]
        for field in ("primary", "offline"):
            package = job[field]
            assert package["entries"] == 2225 and package["installedBytes"] == trial.installed_bytes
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
    # The two pull request jobs share a checkout and installed inventory.
    # Preserve the earlier unequal Factorial core on different CPU targets.
    first = trial.jobs[0][3]
    expected = {(i, "C") for i, job in enumerate(trial.jobs) if job[3] != first}
    assert core_differences(summaries) == expected


def check(trial, prior):
    revision = trial.revision
    data = (directory / f"dispatch-{revision[:7]}.jsonl").read_bytes()
    assert hashlib.sha256(data).hexdigest() == trial.sha
    records = [json.loads(line) for line in data.splitlines()]
    verify(records, prior, trial)

    def mismatch(i):
        label = trial.jobs[i][3]
        assert label in {"alternate", "observed"}
        return prior["alternate" if label == "observed" else "observed"]["C"]

    wrong = mismatch(2)
    wrong_bits = mismatch(0)["estimateBits"]["estimates/qrDifference"]
    wrong_target = "SkylakeX" if trial.jobs[1][2] == "Haswell" else "Haswell"

    def obs(rows, position):
        return rows[position]["observations"]

    def studies(rows, position):
        return obs(rows, position)[1]["studies"]

    def number(rows, position):
        return studies(rows, position)["C"]["numerics"]

    def changed_study(study, replacement):
        bits = replacement["estimateBits"]["estimates/qrDifference"]
        return dict(study, core=replacement["core"], numerics=dict(study["numerics"], solverBits=bits))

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
        lambda r: studies(r, 2).update(C=changed_study(studies(r, 2)["C"], wrong)),
        lambda r: studies(r, 2)["C"].update(core=wrong["core"]),
        lambda r: studies(r, 0)["A"].update(numerics=number(r, 0)),
        lambda r: studies(r, 1)["B"]["numerics"].update(targets=[wrong_target] * 2),
        lambda r: studies(r, 1)["B"].pop("numerics"),
        lambda r: number(r, 0).update(solverBits=wrong_bits),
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
                verify(copy, prior, trial)
        except (ValueError, AssertionError):
            continue
        raise AssertionError("Changed container record accepted")
    print(revision[:7], "three container reports and", len(faults), "alterations checked")


def main():
    assert {p.name for p in directory.glob("dispatch-*.jsonl")} == {
        f"dispatch-{trial.revision[:7]}.jsonl" for trial in trials
    }
    prior = reference()
    for trial in trials:
        check(trial, prior)


if __name__ == "__main__":
    main()
