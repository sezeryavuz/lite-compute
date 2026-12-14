"""Check pooled ranks near balance against exact binary and paired-rank constructions."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
from fractions import Fraction
from pathlib import Path

from client import lab
from domain import col, fit, independent, source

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


def exercise():
    errors = []
    with lab() as c:
        for key, case in cases.items():
            v = source(c, measurements(case), schema)
            value = fit(c, v, "kruskal", response="x", group="group", design=independent)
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
    assert not errors, errors
    print("Seven tied or balanced rank calculations checked, including 150,000 observations")


if __name__ == "__main__":
    exercise()
