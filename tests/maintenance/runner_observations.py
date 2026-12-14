"""Review synthetic amd64 comparisons with recorded binary64 values and paired builds."""

# SPDX-License-Identifier: Apache-2.0
import json
import re
import struct
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observations import (
    check_field,
    decision,
    exported,
    known_answers,
    locate,
    stored,
    validate_report,
)

directory = Path("docs/evidence")


def verify_numbers(name, row, previous, earlier, *, wide=True):
    # The jobs compared full diagnostics. Only counts, digests and maxima survive here.
    enabled = ["avx2", "avx512f", "fma"] if wide else ["avx2", "fma"]
    assert row["configuration"] == dict(target="linux-amd64", blas="OpenBLAS", enabled=enabled)
    assert re.fullmatch(r"[a-f0-9]{64}", row["diagnosticsSHA256"])
    changed = row["diagnosticsSHA256"] != previous["hashes"]["diagnostics"]
    assert changed == (row["diagnostics"]["changed"] > 0)
    bits = row["estimateBits"]
    entries = row["estimates"]["differences"]
    assert set(bits) == set(entries)
    estimates = deepcopy(previous["estimates"])
    for path, value in bits.items():
        keys = path.split("/")
        check_field(name, "estimates", keys)
        field = keys[-2] if keys[-1].isdigit() else keys[-1]
        assert re.fullmatch(r"[a-f0-9]{16}", value)
        y = struct.unpack(">d", bytes.fromhex(value))[0]
        node, index = locate(estimates, keys)
        x = node[index]
        assert decision(field, x, y)[0]
        assert entries[path] == dict(changed=1, maxAbsolute=abs(x - y))
        node[index] = y
    if name == "A":
        assert not bits and previous["hashes"]["core"] == row["core"]
    else:
        known_answers(name, estimates)
        assert exported(name, estimates) == row["core"]

    # Only after independent numerical checks, compare with the previous
    # observation. Two versioned method changes were expected in this trial.
    old = earlier.get(row["core"])
    assert old and old["name"] == name
    validate_report(name, old)
    for key in ("diagnostics", "estimates"):
        assert row[key] == old[key]
    extra = {"A": [], "B": ["method"], "C": ["method", "recipe"]}[name]
    assert row["layers"] == sorted(old["layers"] + extra)


def verify_jobs(report, series, *, installed=302333483):
    jobs = report["jobs"]
    assert len(jobs) == len(series) == 3
    assert len({r[k] for r in jobs for k in ("client", "container")}) == 6
    assert set(report["observed"]) == set("ABC")
    by_checkout = {}
    for job, s in zip(jobs, series, strict=True):
        for key in ("revision", "tree"):
            assert s[key] == report[key]
        assert s["job"] == job["container"] and s["run"] == job["run"]
        assert s["checkout"] == job["checkout"]
        if job != jobs[0]:
            assert s["checkout"] == report["merge"]
        for name, record in report["observed"].items():
            assert s["observations"][1]["studies"][name]["core"] == record["core"]
        assert job["primary"]["image"] == s["image"]
        for key in ("primary", "offline"):
            data = job[key]
            assert all(
                re.fullmatch("[0-9a-f]{64}", data[k]) for k in ("image", "executable", "inventory")
            )
            assert data["entries"] == 2225 and data["installedBytes"] == installed
            assert 0 < data["compressedSaveBytes"] <= 300 << 20
            pair = data["executable"], data["inventory"]
            assert by_checkout.setdefault(job["checkout"], pair) == pair
    assert len(by_checkout) == len(set(by_checkout.values())) == 2


def verify():
    report = json.loads((directory / "comparison-e48b687.json").read_bytes())
    series = [json.loads(line) for line in (directory / "runner-e48b687.jsonl").read_bytes().splitlines()]
    earlier = json.loads((directory / "deltas-6529b00.json").read_bytes())["observations"]
    previous = {k: json.loads(stored(k)["result.json"]) for k in "ABC"}

    def check(data):
        verify_jobs(data, series)
        for name, row in data["observed"].items():
            verify_numbers(name, row, previous[name], earlier)

    check(report)
    faults = (
        lambda r: r["jobs"][2]["offline"].update(inventory="a" * 64),
        lambda r: r["jobs"][0]["primary"].update(compressedSaveBytes=(300 << 20) + 1),
        lambda r: r["jobs"][1].update(checkout=r["revision"]),
        lambda r: r["jobs"][1].update(container=r["jobs"][0]["container"]),
        lambda r: r["observed"]["B"]["estimateBits"].update({"estimates/p": "7ff0000000000000"}),
        lambda r: r["observed"]["B"]["estimateBits"].update({"estimates/p": "3fb47b545aae966d"}),
        lambda r: r["observed"]["A"].update(diagnosticsSHA256="0" * 64),
        lambda r: r["observed"]["C"]["layers"].remove("recipe"),
        lambda r: r["observed"]["C"]["estimateBits"].pop("estimates/qrDifference"),
        lambda r: r["observed"]["C"]["diagnostics"]["differences"]["leverage"].update(changed=1),
        lambda r: r["observed"]["C"].update(core="b" * 64),
    )
    for fault in faults:
        bad = deepcopy(report)
        fault(bad)
        try:
            check(bad)
        except AssertionError:
            continue
        raise AssertionError("Changed observation accepted")
    print("Three amd64 clients, three pairs of image builds and", len(faults), "faults verified")


if __name__ == "__main__":
    verify()
