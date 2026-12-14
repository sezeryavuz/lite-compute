"""A relative numerical tolerance must never reconcile different integer cutoffs."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import struct

from client import lab, sha
from domain import method_id
from quantiles import probabilities
from replay import encode, rewrite


def core(estimates):
    # The declared calculator stores every estimate value as a binary64.
    # The wire JSON represents integral floats without a decimal point.
    def bits(v):
        return {"f64": struct.pack(">d", v).hex()}

    def fixed(m):
        return {k: (bits(v) if type(v) is float else v) for k, v in m.items()}

    return sha(
        encode(
            dict(
                estimates,
                parameters=fixed(estimates["parameters"]),
                values=[bits(v) for v in estimates["values"]],
            )
        )
    )


def diagnostic(c, v, package, expected, delta, index):
    label = "diagnostics.jsonl"
    rows = [json.loads(line) for line in package[0][label].splitlines()]
    assert len(rows) == 41 and all(row["value"] == expected for row in rows)
    rows[index]["value"] += delta
    assert rows[index]["value"] != expected
    data = b"".join(encode(row) + b"\n" for row in rows)

    def alter(reference):
        h = reference["hashes"]
        estimates = reference["estimates"]
        assert h["core"] == core(estimates)
        assert h["estimates"] == sha(encode(estimates))
        h["diagnostics"] = sha(data)
        if index < 40:
            estimates["values"][index] += delta
            h["core"] = core(estimates)
            h["estimates"] = sha(encode(estimates))

    updated = rewrite(package, "result.json", alter)
    files, sums = rewrite(
        updated,
        "manifest.json",
        lambda m: next(p for p in m["parts"] if p["label"] == label).update(
            bytes=len(data), sha256=sha(data)
        ),
    )
    req = dict(
        manifest=json.loads(files["manifest.json"]),
        plan=json.loads(files["recipe.json"]),
        environment=json.loads(files["environment.json"]),
        reference=json.loads(files["result.json"]),
        checksums=sums,
        version=v["id"],
        diagnosticDraft=c.post("/datasets/" + v["dataset"] + "/drafts", data)["id"],
    )
    _, header = c.call("POST", "/replays/preview", req)
    result = c.wait(c.post("/replays", req, match=header["ETag"]))
    report = result["verification"]
    detail = report["diagnostics"]
    assert report["cache"] is False and report["first"] == ("diagnostics" if index >= 40 else "core")
    assert detail["changed"] == 1
    (item,) = detail["sample"]
    assert item["path"] == f"diagnostics/{index}/value"
    assert item["reference"] == expected + delta and item["observed"] == expected
    print(index, expected, delta, report["state"], item["rule"], flush=True)
    if index < 40:
        estimates = report["estimates"]
        assert estimates["changed"] == 1
        (sample,) = estimates["sample"]
        assert sample["path"] == f"estimates/values/{index}"
        if sample["within"] or estimates["failed"] != 1:
            return False
    return report["state"] == "different" and detail["failed"] == 1 and not item["within"]


def run(c):
    v = probabilities(c, [0.5] * 41)
    # For integer Poisson mean lambda, the sole integer between
    # lambda - log(2) and lambda + 1/3 is lambda (Choi, 1994).
    # A symmetric odd binomial CDF first reaches 1/2 at floor(n/2).
    cases = [
        ("pois", dict(mean=10**10), 10**10, 1),
        ("binom", dict(n=99, probability=0.5), 49, math.ulp(49.0)),
    ]
    results = []
    for family, params, median, delta in cases:
        req = dict(
            method=method_id("distribution"),
            floatReview=True,
            response="target",
            distribution=family,
            operation="quantile",
            parameters=params,
        )
        study = c.fit(v, req)
        assert study["result"]["estimates"]["values"] == [median] * 40
        original = c.export(study)
        for index in (0, 40):
            results.append(diagnostic(c, v, original, median, delta, index))
        assert c.export(study) == original
    assert all(results), results
    print("All four count changes refused in the preview and later rows")


if __name__ == "__main__":
    with lab() as client:
        run(client)
