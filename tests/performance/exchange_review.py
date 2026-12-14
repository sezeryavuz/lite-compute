"""Re-evaluate transfers for the three synthetic studies without the application."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import math
import re
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

# The study contract fixes these limits independently of any manifest.
absolute = Decimal("1e-12")
relative = Decimal("1e-10")
log_limit = Decimal("1e-6")
counts = {"A": (7, 6, 5), "B": (10, 9, 7), "C": (120000,) * 3}
measurements = set(
    "df estimate mean min max variance skewness se interval statistic sse tss r2 adjustedR2 "
    "residualSD rmse orthogonality qrDifference scaledCondition rawCondition "
    "fitted cook leverage normalQuantile residual".split()
)


def decision(field, x, y):
    assert type(x) in (int, float) and type(y) in (int, float)
    assert math.isfinite(x) and math.isfinite(y) and x != y
    a, b = Decimal(x), Decimal(y)
    if field == "p":
        assert 0 < a <= 1 and 0 < b <= 1
        if a < Decimal("1e-8"):
            return abs(a.ln() - b.ln()) <= log_limit, "absolute log probability"
    if field == "logP":
        return abs(a - b) <= log_limit, "absolute log probability"
    assert field in measurements or field == "p", field
    return abs(a - b) <= absolute + relative * abs(a), "absolute plus relative"


# The first five reports predate dual export. Only those reports can omit
# field counts from the independent client. Scalar counts include strings,
# nulls and flags. A uses exact vectors without a separate diagnostic part.
historic = {"7508f4c", "4cfe54a", "a365502", "559e6dc", "88ceb69"}
# Name -> diagnostic rows, fields per row, estimate fields
layout = {"A": (0, 0, 14 + 2 + 2 * 3), "B": (7, 5, 14 + 2 * 6), "C": (120000, 7, 19 + 3 * 10)}


def check_executions(name, executions, report):
    assert type(executions) is list and len(executions) == 2
    known = {
        "darwin-arm64": ("Accelerate", ["asimd", "sve"]),
        "linux-arm64": ("OpenBLAS", ["asimd", "sve"]),
        "linux-amd64": ("OpenBLAS", ["avx2", "avx512f", "fma"]),
    }
    spec = Path(__file__).resolve().parents[2] / "web/openapi.json"
    names = json.loads(spec.read_bytes())["components"]["schemas"]["BLASTargets"]["x-litecompute-targets"]
    for item in executions:
        target = item["target"]
        assert target in known and re.fullmatch("[a-f0-9]{64}", item["sha256"])
        library, flags = known[target]
        assert item["blas"] == library
        assert item["enabled"] == [flag for flag in flags if flag in item["enabled"]]
        fields = {"target", "sha256", "blas", "enabled"}
        if name != "A" and target.startswith("linux-"):
            fields.add("blasTargets")
            pair = item["blasTargets"]
            assert type(pair) is list and len(pair) in (0, 2)
            assert all(label in names[target.split("-")[1]] for label in pair)
        assert set(item) == fields
    hashes = [item["sha256"] for item in executions]
    different = hashes[0] != hashes[1]
    assert report["environmentChanged"] is different
    if different:
        assert report["environmentDigests"] == hashes
    else:
        assert executions[0] == executions[1] and "environmentDigests" not in report


def execution_controls():
    left = dict(target="darwin-arm64", enabled=["asimd"], blas="Accelerate", sha256="a" * 64)
    right = dict(target="linux-amd64", enabled=["avx2", "fma"], blas="OpenBLAS", sha256="b" * 64)
    dual = dict(right, blasTargets=["Haswell"] * 2)
    hashes = [left["sha256"], right["sha256"]]
    changed = dict(environmentChanged=True, environmentDigests=hashes)
    same = dict(environmentChanged=False)
    check_executions("A", [left, right], changed)
    check_executions("B", [dual, dual], same)
    check_executions("C", [left, dual], changed)
    for study, records, report in [
        ("A", [left, dual], changed),
        ("B", [left, right], changed),
        ("B", [left, dict(dual, blasTargets=["NeoverseN1"] * 2)], changed),
        ("B", [left, dict(dual, blasTargets=["synthetic-canary"] * 2)], changed),
        ("B", [left, dict(dual, blasTargets=["Haswell"])], changed),
        ("B", [left, dict(dual, enabled=["fma", "avx2"])], changed),
        ("B", [left, dict(dual, enabled=["sve"])], changed),
        ("B", [left, dict(dual, extra=True)], changed),
        ("C", [left, dual], dict(changed, environmentDigests=hashes[::-1])),
        ("C", [left, dual], same),
        ("C", [left, dict(dual, sha256=hashes[0])], same),
        ("C", [left, dict(dual, sha256="d" * 63)], changed),
        ("C", [left, dual], dict(environmentChanged=True)),
        ("C", [left, left], dict(same, environmentDigests=hashes)),
    ]:
        try:
            check_executions(study, records, report)
        except (AssertionError, KeyError):
            continue
        raise AssertionError("Inconsistent environment record")


def check_details(name, item):
    rows, width, estimates = layout[name]
    audit = item["independent"]
    report = item["report"]
    assert set(audit) == {
        "rows",
        "estimates",
        "diagnostics",
        "destinationManifest",
        "referenceDetails",
        "destinationDetails",
    }
    assert type(audit["rows"]) is int and audit["rows"] == rows
    for key in ("destinationManifest", "referenceDetails", "destinationDetails"):
        assert re.fullmatch(r"[0-9a-f]{64}", audit[key])
    for section, fields in (("estimates", estimates), ("diagnostics", rows * width)):
        totals = audit[section]
        assert set(totals) == {"fields", "changed"}
        assert type(totals["fields"]) is type(totals["changed"]) is int
        assert totals["fields"] == fields and 0 <= totals["changed"] <= fields
        assert totals["changed"] == report.get(section, {}).get("changed", 0)
        assert bool(totals["changed"]) == (section in (report["differences"] or ()))
    different = audit["referenceDetails"] != audit["destinationDetails"]
    assert different == bool(audit["diagnostics"]["changed"])


def check_field(name, label, keys):
    assert keys[0] == label
    if label == "diagnostics":
        assert len(keys) == 3 and re.fullmatch("0|[1-9][0-9]{0,5}", keys[1])
        assert int(keys[1]) < layout[name][0]
        if name == "B":
            assert keys[2] == "normalQuantile"
        else:
            assert keys[2] in {"cook", "leverage", "normalQuantile", "residual", "fitted"}
        return
    assert label == "estimates" and name in {"B", "C"}
    if name == "B":
        assert re.fullmatch(
            r"(df|estimate|p|se|statistic|interval/[01]|groups/[AB]/(min|max|mean|variance|skewness))",
            "/".join(keys[1:]),
        )
    else:
        assert re.fullmatch(
            r"(sse|tss|r2|adjustedR2|rmse|residualSD|orthogonality|qrDifference|rawCondition|"
            r"scaledCondition|coefficients/[012]/(estimate|statistic|logP|se|interval/[01]))",
            "/".join(keys[1:]),
        )


def inspect_section(label, section, name):
    n, f = section["changed"], section["failed"]
    rows, width, estimates = layout[name]
    limit = rows * width if label == "diagnostics" else estimates
    assert type(n) is type(f) is int and 0 <= f <= n and 0 < n <= limit
    entries = section["sample"]
    assert len(entries) == min(64, n)
    paths = set()
    exceptions = 0
    for e in entries:
        path = e["path"]
        assert path not in paths
        paths.add(path)
        keys = path.split("/")
        check_field(name, label, keys)
        field = keys[-2] if keys[-1].isdigit() else keys[-1]
        ok, rule = decision(field, e["reference"], e["observed"])
        assert ok is e["within"] and rule == e["rule"], path
        exceptions += not ok
    assert (exceptions == 0) == (f == 0) and exceptions <= f <= exceptions + n - len(entries)
    return len(entries)


def review_revision(path):
    studies = json.loads(path.read_bytes())
    rev = path.stem.split("-")[-1]
    assert set(studies) == set(counts)
    revision = studies["A"]["source"]
    assert revision.startswith(rev) and re.fullmatch("[0-9a-f]{40}", revision)
    seen = 0
    for name, entry in studies.items():
        assert entry["source"] == revision == entry["destination"]
        for key in ("manifest", "before", "after"):
            assert re.fullmatch("[a-f0-9]{64}", entry[key])
        assert ("independent" in entry) == (rev not in historic)
        if "independent" in entry:
            check_details(name, entry)
        report = entry["report"]
        if rev not in historic | {"050a1eb", "8463f08", "796909d"}:
            check_executions(name, entry["executions"], report)
        assert report["cache"] is False and report["environmentChanged"] is True
        layers = report["differences"]
        assert report["first"] == layers[0] == "environment" and len(set(layers)) == len(layers)
        assert set(layers) <= {"environment", "core", "summary", "estimates", "diagnostics"}
        assert ("core" in layers) == (entry["before"] != entry["after"]) == ("estimates" in layers)
        errors = 0
        for label in ("estimates", "diagnostics"):
            assert (label in layers) == (label in report)
            if label in report:
                seen += inspect_section(label, report[label], name)
                errors += report[label]["failed"]
        if rev == "7508f4c" and name == "C":
            assert report["estimates"]["failed"] == 2 and report["diagnostics"]["failed"] == 60000
            assert report["state"] == "different"
        else:
            assert not errors
            assert report["state"] == ("exact match" if len(layers) == 1 else "within tolerance")
        if name == "A":
            assert layers == ["environment"]
    return studies, seen


def check_counterexamples():
    example = dict(
        path="diagnostics/6/residual",
        reference=1.0,
        observed=1.000000000001,
        within=True,
        rule="absolute plus relative",
    )
    section = dict(changed=1, failed=0, sample=[example])
    assert inspect_section("diagnostics", section, "C") == 1
    for change in (
        dict(failed=1),
        dict(changed=2, sample=[example, example]),
        dict(sample=[dict(example, observed=1.01)]),
        dict(sample=[dict(example, observed=math.inf)]),
        dict(sample=[dict(example, path="diagnostics/120000/residual")]),
        dict(sample=[dict(example, path="diagnostics/01/residual")]),
        dict(sample=[dict(example, path="diagnostics/1/mean")]),
        dict(sample=[dict(example, path="diagnostics/6/record")]),
        dict(sample=[dict(example, rule="absolute log probability")]),
    ):
        try:
            inspect_section("diagnostics", dict(section, **change), "C")
        except AssertionError:
            continue
        raise AssertionError("Invalid diagnostic evidence accepted")


def check_inconsistent_totals():
    details = dict(
        rows=7,
        estimates=dict(fields=26, changed=1),
        diagnostics=dict(fields=35, changed=0),
        destinationManifest="a" * 64,
        referenceDetails="b" * 64,
        destinationDetails="b" * 64,
    )
    report = dict(differences=["environment", "estimates"], estimates=dict(changed=1))
    check_details("B", dict(report=report, independent=details))
    for invalid in [
        {},
        dict(details, rows=6),
        dict(details, rows=7.0),
        dict(details, diagnostics=dict(fields=28, changed=0)),
        dict(details, estimates=dict(fields=26, changed=0)),
        dict(details, estimates=dict(fields=26, changed=True)),
        dict(details, destinationDetails="c" * 64),
        dict(details, destinationManifest="d" * 63),
    ]:
        try:
            check_details("B", dict(report=report, independent=invalid))
        except AssertionError:
            continue
        raise AssertionError("Invalid totals accepted")
    examples = [
        dict(
            path=f"diagnostics/{i}/residual",
            reference=1.0,
            observed=1.00000000001,
            within=True,
            rule="absolute plus relative",
        )
        for i in range(64)
    ]
    try:
        inspect_section("diagnostics", dict(changed=840001, failed=0, sample=examples), "C")
    except AssertionError:
        return
    raise AssertionError("More changes than fields accepted")


def compare_directions(sent, received):
    """Check two independently generated exports from reciprocal executions.

    The numerical checks in review_revision run separately in each direction
    because the allowed error may depend on the reference value. This check
    also binds each source to the other run's independently exported output.
    """
    assert set(sent) == set(received) == set(counts)
    for name, outbound in sent.items():
        back = received[name]
        assert [e["target"] for e in outbound["executions"]] == ["darwin-arm64", "linux-arm64"]
        assert back["executions"] == outbound["executions"][::-1]
        assert outbound["source"] == back["destination"]
        assert outbound["destination"] == back["source"]
        for a, b in ((outbound, back), (back, outbound)):
            assert a["before"] == b["after"]
            assert a["manifest"] == b["independent"]["destinationManifest"]
            assert a["independent"]["referenceDetails"] == b["independent"]["destinationDetails"]
        for key in ("differences", "first", "state", "cache", "environmentChanged"):
            assert outbound["report"][key] == back["report"][key]
        assert outbound["report"]["environmentDigests"] == back["report"]["environmentDigests"][::-1]
        for layer in ("estimates", "diagnostics"):
            assert outbound["independent"][layer] == back["independent"][layer]
            ab, ba = [s["report"].get(layer) for s in (outbound, back)]
            if not outbound["independent"][layer]["changed"]:
                assert ab is None and ba is None
                continue
            assert ab["failed"] == ba["failed"] == 0 and ab["changed"] == ba["changed"]
            for x, y in zip(ab["sample"], ba["sample"], strict=True):
                # Require the complete binary64 values in reverse order.
                assert x["path"] == y["path"] and x["within"] is y["within"] is True
                assert float(x["observed"]).hex() == float(y["reference"]).hex()
                assert float(x["reference"]).hex() == float(y["observed"]).hex()


def reciprocal_checks(outbound, back):
    compare_directions(outbound, back)
    faults = (
        lambda r: r.pop("B"),
        lambda r: r["A"].update(manifest="f" * 64),
        lambda r: r["C"].update(after=r["C"]["before"]),
        lambda r: r["A"].update(source="0" * 40),
        lambda r: r["C"]["independent"].update(referenceDetails="0" * 64),
        lambda r: r["C"]["independent"].update(
            destinationManifest=outbound["C"]["independent"]["destinationManifest"]
        ),
        lambda r: r["B"]["executions"].reverse(),
        lambda r: r["B"]["report"]["environmentDigests"].reverse(),
        lambda r: r["C"]["report"].update(state="exact match"),
        lambda r: r["B"]["report"].update(cache=True),
        lambda r: r["C"]["report"]["estimates"]["sample"][0].update(reference=0),
        lambda r: r["C"]["report"]["diagnostics"]["sample"].pop(),
        lambda r: r["C"]["report"]["diagnostics"]["sample"][-1].update(path="diagnostics/1000/cook"),
        lambda r: r["C"]["report"].update(estimates=outbound["C"]["report"]["estimates"]),
        lambda r: r["C"]["independent"]["diagnostics"].update(changed=0),
    )
    for alter in faults:
        changed = deepcopy(back)
        alter(changed)
        try:
            compare_directions(outbound, changed)
        except (AssertionError, KeyError, ValueError):
            continue
        raise AssertionError("Inconsistent return transfer accepted")
    print("Both directions agreed for three studies and rejected", len(faults), "altered returns")


def review(directory):
    check_counterexamples()
    check_inconsistent_totals()
    execution_controls()
    paired = {
        "d0c93c5": (
            "f6d8f0b35957e3b3a0edf009d2a45d8118d7cb401a2d0d05bb2bfb6b5f5694ef",
            "9a15c9500341a0d715848563fc107833498be7ccc7cc724a3d6bd68b9b70c088",
        ),
        "4ed61ad": (
            "38fca06a0d9f9d0308acab5f3f23f0a6cc75b1c5c0ac26c15e85263cdabe2848",
            "26e90ae61c253cfcb5c664f9c43fc59cba14b752d8c8e132738ae64208d1f013",
        ),
        "6b939a1": (
            "eead4ddc8dcff6214b285896c738d904e925136b927473036bbe71daebde3f78",
            "d884dd9782980b04d5d87231bc4c581137fcb929adb36c04264c4f4a9428a56e",
        ),
    }
    assert {p.name for p in directory.glob("return-*.json")} == {f"return-{key}.json" for key in paired}
    paths = sorted(directory.glob("exchange-*.json"))
    revisions = {}
    examples = matched = returns = 0
    for path in paths:
        studies, seen = review_revision(path)
        rev = path.stem.split("-")[-1]
        revisions[rev] = studies["A"]["source"]
        examples += seen
        if rev in paired:
            reverse = directory / f"return-{rev}.json"
            other, count = review_revision(reverse)
            reciprocal_checks(studies, other)
            assert hashlib.sha256(path.read_bytes()).hexdigest() == paired[rev][0]
            assert hashlib.sha256(reverse.read_bytes()).hexdigest() == paired[rev][1]
            examples += count
            returns += 1
        for target, side in (("mac", "before"), ("linux", "after")):
            records = directory / f"run-{target}-{rev}.jsonl"
            if not records.exists():
                assert rev not in {"4cfe54a", "a365502", "6b939a1", "d0c93c5"}
                continue
            rows = [json.loads(line) for line in records.read_bytes().splitlines()]
            for name, entry in studies.items():
                group = [r for r in rows if r["workload"] == name]
                assert sorted(r["trial"] for r in group) == list(range(31))
                assert all(r["core"] == entry[side] and r["revision"] == entry["source"] for r in group)
                matched += len(group)
    assert historic <= revisions.keys() and paired.keys() <= revisions.keys() and returns == len(paired)
    print(
        len(paths) + returns,
        "transfers of three studies,",
        examples,
        "sampled changes and",
        matched,
        "matching trial digests",
    )
    return revisions


if __name__ == "__main__":
    review(Path(__file__).resolve().parents[2] / "docs/evidence")
