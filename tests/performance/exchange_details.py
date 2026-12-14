"""Compare two complete synthetic exports without using a server verdict as the oracle."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import io
import json
from statistics import NormalDist

from estimate_digest import exported
from exchange_review import counts, decision


class Layer:
    def __init__(self):
        self.examples = {}
        self.fields = self.changed = self.failed = 0

    def walk(self, x, y, path, field=""):
        if isinstance(x, dict):
            assert isinstance(y, dict) and x.keys() == y.keys(), path
            for k in sorted(x):
                self.walk(x[k], y[k], path + "/" + k, k)
        elif isinstance(x, list):
            assert isinstance(y, list) and len(x) == len(y), path
            for i, (a, b) in enumerate(zip(x, y, strict=True)):
                self.walk(a, b, path + "/" + str(i), field)
        else:
            self.fields += 1
            assert type(x) is type(y) or all(type(t) in (int, float) for t in (x, y)), path
            if x == y:
                return
            ok, rule = decision(field, x, y)
            self.changed += 1
            self.failed += not ok
            if len(self.examples) < 64:
                self.examples[path] = (x, y, rule, ok)
            elif not ok and self.failed == 1:
                self.examples.popitem()
                self.examples[path] = (x, y, rule, ok)

    def check(self, report):
        if not self.changed:
            assert report is None or (report["changed"] == report["failed"] == 0 and not report["sample"])
        else:
            assert self.changed == report["changed"] and self.failed == report["failed"]
            examples = report["sample"]
            assert len(examples) == len(self.examples)
            assert self.examples == {
                e["path"]: (e["reference"], e["observed"], e["rule"], e["within"]) for e in examples
            }
        assert self.failed == 0
        return dict(fields=self.fields, changed=self.changed)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def check_assay(data, same):
    expected = [("B", 5, [12, 12, 13, 15]), ("A", 1, [10, 11, 12])]
    rows = iter(data.splitlines())
    normal = NormalDist()
    for group, start, values in expected:
        for i, reading in enumerate(values):
            row = json.loads(next(rows))
            assert row["group"] == group and row["record"] == start + i
            assert row["value"] == reading and row["extreme"] is False
            same(row["normalQuantile"], normal.inv_cdf((i + 0.5) / len(values)))
    assert next(rows, None) is None


def reference(name, parts):
    # Import only the independent test helpers. No worker calculation or
    # server comparison code is available to this client.
    from domain import close, references
    from factorial_diagnostics import check, same
    from factorial_tails import compare_fit
    from motion import vectors
    from motion_diagnostics import diagnostics

    result = json.loads(parts["result.json"])
    e, h = result["estimates"], result["hashes"]
    assert result["counts"] == dict(zip(("total", "selected", "used"), counts[name], strict=True))
    if name == "A":
        assert "diagnostics.jsonl" not in parts
        assert h["diagnostics"] == diagnostics(0)[1]
        for k in ("selected", "used", "recipe", "typed", "core"):
            assert h[k] == (vectors[k][0] if k in ("typed", "core") else vectors[k])
        assert e["slope"]["value"] == "2/1" and e["slope"]["unit"] == "m/s"
    else:
        assert exported(name, e) == h["core"]
        data = parts["diagnostics.jsonl"]
        assert digest(data) == h["diagnostics"]
        if name == "B":
            assert e["estimate"] == 2 and e["unit"] == "mg/L" and e["direction"] == "B minus A"
            close([e["statistic"], e["df"], e["se"], e["p"], *e["interval"]], references["welch"])
            check_assay(data, same)
        else:
            assert name == "C"
            close([c["estimate"] for c in e["coefficients"]] + [e["r2"]], [10, 2, -3, 13 / 14])
            compare_fit(e)
            check(e, data)
    return result


def compare(name, before, after, report):
    old, new = [reference(name, parts) for parts in (before, after)]
    assert before["source-01.csv"] == after["source-01.csv"]
    assert old["warnings"] == new["warnings"]
    h, g = old["hashes"], new["hashes"]
    assert h.keys() == g.keys()
    differences = {key for key in h if g[key] != h[key]}
    if before["environment.json"] != after["environment.json"]:
        differences.add("environment")
    assert set(report["differences"] or ()) == differences
    assert differences <= {"core", "estimates", "diagnostics", "summary", "environment"}
    estimates = Layer()
    estimates.walk(old["estimates"], new["estimates"], "estimates")
    rows = Layer()
    detail = "diagnostics.jsonl"
    a, b = [io.BytesIO(parts.get(detail, b"")) for parts in (before, after)]
    total = 0
    for i, (x, y) in enumerate(zip(a, b, strict=True)):
        rows.walk(json.loads(x), json.loads(y), "diagnostics/" + str(i))
        total += 1
    assert total == (0 if name == "A" else counts[name][2])
    if name == "A":
        assert differences <= {"environment"}
    return dict(
        destinationManifest=digest(after["manifest.json"]),
        rows=total,
        estimates=estimates.check(report.get("estimates")),
        diagnostics=rows.check(report.get("diagnostics")),
        referenceDetails=h["diagnostics"],
        destinationDetails=g["diagnostics"],
    )
