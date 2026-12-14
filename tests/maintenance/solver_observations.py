"""Cross-check two synthetic amd64 solver traces and the corresponding client results."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import struct
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from runner_observations import directory, stored, verify_jobs, verify_numbers

revision = "c98e63b4253b35b27c19262d06c60d20cc84d3f5"
merge = "be05657d94177d37bbfc8107971ca5197d948bbf"
jobs = [
    [49218440902, 151414231911, 151414231883, 151414231611],
    [49218443902, 151414240210, 151414240293, 151414240301],
    [49218461166, 151414295564, 151414295435, 151414295496],
]


def inspect_trace(trace, request, target):
    assert set(trace) == {
        "request",
        "reported",
        "before",
        "corrected",
        "components",
        "inside",
        "restored",
        "discrepancy",
    }
    assert trace["request"] == request and trace["reported"] == [target, target]
    for step in ("before", "corrected"):
        assert len(trace[step]) == 2
        for beta in trace[step]:
            for x, y in zip(beta, (0, 2, -3), strict=True):
                assert type(x) is float and math.isfinite(x) and abs(x - y) <= 1e-10
    left, right = trace["corrected"]
    assert (
        [x != y for x, y in zip(left, right, strict=True)] == trace["components"] == [True, False, False]
    )
    assert left[1:] == right[1:] == [2, -3]
    offsets = left[0], right[0]
    assert [abs(x) <= 2**-54 for x in offsets] == trace["inside"] == [True, True]
    assert [10 + x for x in offsets] == trace["restored"] == [10, 10]
    delta = abs(left[0] - right[0])
    assert delta == trace["discrepancy"] and delta > 0
    return struct.pack(">d", delta).hex()


def inspect(report, series, previous, earlier):
    assert report["revision"] == revision and report["merge"] == merge
    verify_jobs(report, series, installed=302382635)
    # Quality, client and container are separate jobs. Never infer the targets
    # reported by the quality job from instructions available on another machine.
    by_target = {}
    for i, job in enumerate(report["jobs"]):
        assert [job[k] for k in ("run", "quality", "client", "container")] == jobs[i]
        assert job["sample"] == ("observed" if i else "alternate")
        expected = [("auto", "SkylakeX"), ("Haswell", "Haswell")] if i < 2 else [("auto", "Haswell")]
        for trace, (request, name) in zip(job["trace"], expected, strict=True):
            bits = inspect_trace(trace, request, name)
            pair = (trace["before"], trace["corrected"], bits)
            assert by_target.setdefault(name, pair) == pair
    assert by_target["SkylakeX"][-1] != by_target["Haswell"][-1]
    for label, target in (("observed", "SkylakeX"), ("alternate", "Haswell")):
        assert set(report[label]) == set("ABC")
        for name, comparison in report[label].items():
            verify_numbers(name, comparison, previous[name], earlier, wide=label == "observed")
            assert comparison["diagnosticsSHA256"] == report["observed"][name]["diagnosticsSHA256"]
        # Require exact agreement on the diagnostic with both client records.
        assert report[label]["C"]["estimateBits"]["estimates/qrDifference"] == by_target[target][-1]
    assert set(earlier) == {
        row["core"] for label in ("observed", "alternate") for row in report[label].values()
    }
    for name in "ABC":
        left, right = [dict(report[label][name]["estimateBits"]) for label in ("observed", "alternate")]
        if name == "C":
            assert left.pop("estimates/qrDifference") != right.pop("estimates/qrDifference")
        assert left == right


def verify():
    report = json.loads((directory / "solver-c98e63b.json").read_bytes())
    series = [json.loads(line) for line in (directory / "runner-c98e63b.jsonl").read_bytes().splitlines()]
    earlier = json.loads((directory / "deltas-6529b00.json").read_bytes())["observations"]
    previous = {k: json.loads(stored(k)["result.json"]) for k in "ABC"}
    inspect(report, series, previous, earlier)
    faults = (
        lambda r: r["jobs"][0].update(sample="observed"),
        lambda r: r["jobs"][1].update(quality=r["jobs"][2]["quality"]),
        lambda r: r["jobs"][0]["trace"].pop(),
        lambda r: r["jobs"][1]["trace"][0].update(request="SkylakeX"),
        lambda r: r["jobs"][0]["trace"][1].update(reported=["Haswell", "SkylakeX"]),
        lambda r: r["jobs"][1]["trace"][0].update(discrepancy=0),
        lambda r: r["jobs"][1]["trace"][0].update(components=[False] * 3),
        lambda r: r["jobs"][2]["trace"][0].update(restored=[9, 10]),
        lambda r: r["jobs"][2]["trace"][0].update(inside=[True, False]),
        lambda r: r["jobs"][0]["trace"][0]["before"][0].__setitem__(0, 1e-17),
        lambda r: r["jobs"][1]["trace"][0]["corrected"][1].__setitem__(0, 1e-16),
        lambda r: r["alternate"]["C"]["configuration"]["enabled"].append("avx512f"),
        lambda r: r.update(alternate=r["observed"]),
        lambda r: r["observed"]["C"].update(diagnosticsSHA256="0" * 64),
        lambda r: r["alternate"]["C"]["estimateBits"].update({"estimates/qrDifference": "0" * 16}),
        lambda r: r["jobs"][2]["offline"].update(installedBytes=302333483),
    )
    for fault in faults:
        changed = deepcopy(report)
        fault(changed)
        try:
            inspect(changed, series, previous, earlier)
        except (AssertionError, ValueError):
            continue
        raise AssertionError("Changed solver record accepted")
    print("Five native traces, two client configurations and", len(faults), "faults checked")


if __name__ == "__main__":
    verify()
