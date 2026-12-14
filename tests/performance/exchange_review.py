"""Re-evaluate transfers for the three synthetic studies without the application."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import re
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


def inspect_section(label, section, size):
    n, f = section["changed"], section["failed"]
    assert type(n) is type(f) is int and 0 <= f <= n and n > 0
    entries = section["sample"]
    assert len(entries) == min(64, n)
    paths = set()
    exceptions = 0
    for e in entries:
        path = e["path"]
        assert path not in paths
        paths.add(path)
        keys = path.split("/")
        assert keys[0] == label
        if label == "diagnostics":
            assert len(keys) == 3 and 0 <= int(keys[1]) < size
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
        report = entry["report"]
        assert report["cache"] is False and report["environmentChanged"] is True
        layers = report["differences"]
        assert report["first"] == layers[0] == "environment" and len(set(layers)) == len(layers)
        assert set(layers) <= {"environment", "core", "summary", "estimates", "diagnostics"}
        assert ("core" in layers) == (entry["before"] != entry["after"]) == ("estimates" in layers)
        errors = 0
        for label in ("estimates", "diagnostics"):
            assert (label in layers) == (label in report)
            if label in report:
                seen += inspect_section(label, report[label], counts[name][2])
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
    assert inspect_section("diagnostics", section, 7) == 1
    for change in (
        dict(failed=1),
        dict(changed=2, sample=[example, example]),
        dict(sample=[dict(example, observed=1.01)]),
        dict(sample=[dict(example, observed=math.inf)]),
        dict(sample=[dict(example, path="diagnostics/7/residual")]),
        dict(sample=[dict(example, path="diagnostics/6/record")]),
        dict(sample=[dict(example, rule="absolute log probability")]),
    ):
        try:
            inspect_section("diagnostics", dict(section, **change), 7)
        except AssertionError:
            continue
        raise AssertionError("Invalid diagnostic evidence accepted")


def review(directory):
    check_counterexamples()
    paths = sorted(directory.glob("exchange-*.json"))
    revisions = {}
    examples = matched = 0
    for path in paths:
        studies, seen = review_revision(path)
        rev = path.stem.split("-")[-1]
        revisions[rev] = studies["A"]["source"]
        examples += seen
        for target, side in (("mac", "before"), ("linux", "after")):
            records = directory / f"run-{target}-{rev}.jsonl"
            if not records.exists():
                assert rev not in {"4cfe54a", "a365502"}
                continue
            rows = [json.loads(line) for line in records.read_bytes().splitlines()]
            for name, entry in studies.items():
                group = [r for r in rows if r["workload"] == name]
                assert sorted(r["trial"] for r in group) == list(range(31))
                assert all(r["core"] == entry[side] and r["revision"] == entry["source"] for r in group)
                matched += len(group)
    assert {"7508f4c", "4cfe54a", "a365502", "559e6dc", "88ceb69"} <= revisions.keys()
    print(
        len(paths),
        "transfers of three studies,",
        examples,
        "sampled changes and",
        matched,
        "matching trial digests",
    )
    return revisions


if __name__ == "__main__":
    review(Path(__file__).resolve().parents[2] / "docs/evidence")
