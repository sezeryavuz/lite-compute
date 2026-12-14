"""Check the complete browser record against the original uploads and export sizes."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import re
from copy import deepcopy
from pathlib import Path

root = Path(__file__).resolve().parents[2]
baseline = json.loads((root / "testdata/study-bytes.json").read_bytes())
raw = sum(baseline[name]["size"] for name in "ABC")
motion = json.loads((root / "testdata/vectors.json").read_bytes())["core"][0]
# These clients did not upload the reference diagnostic streams.
earlier = {
    "15bdf02",
    "27ba249",
    "3938a6b",
    "4a08381",
    "53a901e",
    "67db522",
    "796909d",
    "8463f08",
    "965604e",
    "a20f77f",
    "ebdd9ac",
}


def positive(value):
    assert type(value) in (int, float) and math.isfinite(value) and value > 0
    return value


def size(value):
    assert type(value) is int and value > 0
    return value


def check_visit(row, first):
    columns = {
        "browser",
        "browserRSS",
        "elapsed",
        "errors",
        "pairSeconds",
        "receivedBytes",
        "requests",
        "runs",
        "sentBytes",
        "validations",
        *"ABC",
    }
    assert set(row) == columns and row["errors"] == []
    assert size(row["requests"]) > size(row["validations"]) == 3
    assert re.fullmatch(r"[0-9]+(\.[0-9]+){3}", row["browser"])
    assert size(row["receivedBytes"]) >= raw and size(row["sentBytes"])
    assert size(row["browserRSS"]) and len(row["runs"]) == 3
    elapsed = positive(row["pairSeconds"])
    body = 0
    for key, item, expected in zip(
        "ABC", row["runs"], [(7, 6, 5), (10, 9, 7), (120000,) * 3], strict=True
    ):
        assert set(item) == ({"counts", "core"} if first else {"counts", "core", "state"})
        assert set(item["counts"]) == {"total", "selected", "used"}
        assert tuple(size(item["counts"][k]) for k in ("total", "selected", "used")) == expected
        assert re.fullmatch("[a-f0-9]{64}", item["core"])
        if key == "A":
            assert item["core"] == motion
        result = row[key]
        seconds = positive(result["seconds"])
        if first:
            assert set(result) == {"seconds", "withExport", "bundleBytes"}
            assert size(result["bundleBytes"]) > baseline[key]["size"]
            body += result["bundleBytes"]
            assert positive(result["withExport"]) >= seconds
            elapsed += result["withExport"]
        else:
            assert set(result) == {"seconds"} and item["state"] == "exact match"
            elapsed += seconds
    # Times are rounded to 10 microseconds for individual phases.
    assert positive(row["elapsed"]) + 0.00003 >= elapsed
    if first:
        assert row["sentBytes"] >= body


def retained_format(m):
    assert m["applied"] is False and m["retainedSchema"] == 2 and type(m["retainedSchema"]) is int
    assert type(m["verifiedBytes"]) is int and m["verifiedBytes"] == 0
    assert positive(m["seconds"]) <= 1800
    assert set(m) == {"applied", "retainedSchema", "verifiedBytes", "seconds"}


def audit(rows, upgrade, staged, details=0, *, same_schema=False):
    if same_schema:
        assert upgrade and staged
    expected = ["browser", "disk ready throughExport", "resources"]
    if upgrade:
        expected.append("migration")
    expected.extend(
        ["resources", "backupBytes rollback update", "replay", "resources", "services status"]
    )
    assert [sorted(r) for r in rows] == [s.split() for s in expected]
    assert rows[-1] == dict(services=3, status="verified")
    before, after = rows[0]["browser"], rows[-3]["replay"]
    check_visit(before, True)
    check_visit(after, False)
    assert before["browser"] == after["browser"]
    assert before["runs"] == [dict(core=i["core"], counts=i["counts"]) for i in after["runs"]]
    window, times = rows[1], rows[-4]
    assert positive(window["ready"]) <= 5
    assert window["ready"] + before["elapsed"] <= positive(window["throughExport"]) + 0.00002
    assert raw <= size(window["disk"]) <= size(times["backupBytes"])
    assert positive(times["update"]) <= 1800 and positive(times["rollback"]) <= 1800
    if same_schema:
        retained_format(rows[3]["migration"])
    elif upgrade:
        m = rows[3]["migration"]
        assert m["applied"] is True and positive(m["seconds"]) <= 1800
        assert raw <= size(m["verifiedBytes"]) <= times["backupBytes"]
    if staged:
        # The separate REST measurement gives the size of the original
        # diagnostic streams. Payload counters exclude protocol overhead.
        assert (not upgrade or same_schema) and size(details)
        assert after["receivedBytes"] >= raw + details
        assert sum(before[k]["bundleBytes"] for k in "ABC") >= raw + details


def faults(source, details, *, same_schema=False):
    audit(source, same_schema, True, details, same_schema=same_schema)
    alterations = [
        lambda r: r.pop(3),
        lambda r: r[0]["browser"].update(requests=True),
        lambda r: r[0]["browser"].update(validations=2),
        lambda r: r[0]["browser"].update(sentBytes=raw),
        lambda r: r[0]["browser"].update(pairSeconds=-1),
        lambda r: r[0]["browser"]["A"].update(bundleBytes=42),
        lambda r: r[0]["browser"]["C"].update(withExport=0.01),
        lambda r: r[0]["browser"]["runs"][0].update(core="a" * 64),
        lambda r: r[1].update(disk=raw - 1),
        lambda r: r[1].update(throughExport=0.5),
        lambda r: r[1].update(ready=5.01),
        lambda r: r[-4].update(backupBytes=raw),
        lambda r: r[-4].update(rollback=float("inf")),
        lambda r: r[-3]["replay"].update(receivedBytes=raw + details - 1),
        lambda r: r[-3]["replay"].update(browserRSS=0),
        lambda r: r[-3]["replay"].update(browser="0.1.0.0"),
        lambda r: r[-3]["replay"].update(elapsed=float("nan")),
        lambda r: r[-3]["replay"]["runs"][2].update(core="1" * 64),
        lambda r: r[-3]["replay"]["runs"][1].update(state="different"),
        lambda r: r[-3]["replay"]["runs"][0]["counts"].update(used=6),
        lambda r: r[-3]["replay"]["runs"][2]["counts"].update(total=119999),
        lambda r: r[-1].update(services=2),
    ]
    if same_schema:
        alterations.extend(
            [
                lambda r: r[3]["migration"].update(applied=0),
                lambda r: r[3]["migration"].update(retainedSchema=2.0),
                lambda r: r[3]["migration"].update(verifiedBytes=False),
                lambda r: r[3]["migration"].update(seconds=1801),
                lambda r: r[3]["migration"].update(previous=1),
            ]
        )
    for change in alterations:
        bad = deepcopy(source)
        change(bad)
        try:
            audit(bad, same_schema, True, details, same_schema=same_schema)
        except AssertionError:
            continue
        raise AssertionError("Damaged browser measurements accepted")
    return len(alterations)


def review(directory, series, *, matching=frozenset()):
    verified = rejected = 0
    for revision in series:
        for prefix in ["browser-current", "browser-upgrade"]:
            upgrade = prefix.endswith("upgrade")
            same_schema = upgrade and revision in matching
            staged = same_schema or (not upgrade and revision not in earlier)
            file = directory / f"{prefix}-{revision}.jsonl"
            rows = [json.loads(x) for x in file.read_bytes().splitlines()]
            details = 0
            if staged:
                key = "hosted" if same_schema else "hosted-current"
                service = directory / f"{key}-{revision}.jsonl"
                index = 2 if same_schema else 1
                details = json.loads(service.read_bytes().splitlines()[index])["usage"]["detail"]
                assert size(details) > 0
            audit(rows, upgrade, staged, details, same_schema=same_schema)
            if staged:
                rejected += faults(rows, details, same_schema=same_schema)
            verified += 1
    assert verified and rejected
    print(verified, "browser rehearsals with rollback and", rejected, "damaged records checked")
