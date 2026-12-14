"""Check pooled ranks near balance against exact binary and paired-rank constructions."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
from fractions import Fraction
from pathlib import Path

from client import lab
from domain import col, independent, method_id, preview_error, source

cases = json.loads((Path(__file__).resolve().parents[2] / "testdata/rank-balance.json").read_bytes())
schema = [col("id", "id"), col("group", "text"), col("x", "int64", unit="1")]


def measurements(case):
    sizes = case["sizes"]
    n = sum(sizes)
    if "high" in case:
        offset = 0
        for j, (size, count) in enumerate(zip(sizes, case["high"], strict=True)):
            for i in range(size):
                yield offset + i + 1, "ABCDE"[j], int(i < count)
            offset += size
        return
    for low in range(1, n // 2 + 1):
        group = "ABC"[(low - 1) % 3]
        yield low, group, 3 - low if case["swap"] and low <= 2 else low
        high = n + 1 - low
        yield high, group, high


def boundaries(c, options):
    def table(sizes, constant=False):
        x = [
            ("ABCDEFGHIJKLMNOPQRSTU"[i], 1 if constant else j)
            for i, size in enumerate(sizes)
            for j in range(size)
        ]
        return source(c, [(i, g, y) for i, (g, y) in enumerate(x)], schema)

    preview_error(c, table([6, 6]), "kruskal", "GROUP_SIZE", **options)
    preview_error(c, table([4, 9, 7]), "kruskal", "GROUP_SIZE", **options)
    preview_error(c, table([5] * 21), "kruskal", "GROUP_LIMIT", **options)
    spec = dict(method=method_id("kruskal"), floatReview=True, **options)
    empty = c.fit(table([5] * 3, constant=True), spec, "ALL_TIED")
    assert not empty.get("run")
    result = c.fit(table([5] * 20), spec)["result"]
    e = result["estimates"]
    assert e["statistic"] == 0 and e["p"] == 1 and e["df"] == 19
    assert "TIED_RANK_APPROXIMATION" in result["warnings"]


def exercise():
    errors = []
    with lab() as c:
        options = dict(response="x", group="group", design=independent)
        for key, case in cases.items():
            v = source(c, measurements(case), schema)
            result = c.fit(v, dict(method=method_id("kruskal"), floatReview=True, **options))["result"]
            value = result["estimates"]
            assert result["counts"]["used"] == sum(case["sizes"])
            assert "DISTRIBUTION_COMPARISON" in result["warnings"]
            assert ("TIED_RANK_APPROXIMATION" in result["warnings"]) == ("high" in case)
            assert "chi-square approximation" in value["calculation"]
            expected = {k: float(Fraction(case[k])) for k in ("statistic", "tieCorrection", "p")}
            if expected["p"] < 1e-8:
                expected.pop("p")
                expected["logP"] = float(case["logp"])
            assert value["df"] == case["df"]
            assert value["groups"] == dict(zip("ABCDE", case["sizes"]))
            print(key, *(f"{k}={value[k]:.17g}" for k in expected), flush=True)
            for name, ref in expected.items():
                actual = value[name]
                error = abs(actual - ref)
                limit = 1e-6 if name == "logP" else 1e-12 + 1e-10 * abs(ref)
                if not math.isfinite(actual) or error > limit:
                    errors.append((key, name, actual, ref, limit))
            if value["statistic"] < 0:
                errors.append((key, "negative H"))
        boundaries(c, options)
    assert not errors, errors
    print("Seven tied or balanced rank calculations checked, including 150,000 observations")


if __name__ == "__main__":
    exercise()
