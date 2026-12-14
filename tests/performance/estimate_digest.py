"""Independent binary64 identities for synthetic worker messages and two fixed studies."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import math
import struct
from pathlib import Path


def canonical(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False, separators=(",", ":"))


def identity(value):
    # The worker's transport distinguishes a count of 2 from an estimate of 2.0.
    # Resolve every floating token before encoding the exact value as bytes.
    def pack(number):
        assert math.isfinite(float(number))
        return {"f64": struct.pack("!d", float(number)).hex()}

    typed = json.loads(canonical(value), parse_float=pack)
    return hashlib.sha256(canonical(typed).encode()).hexdigest()


def exported(name, estimates):
    # Only these two examples have this exact layout. JSON presentation
    # can drop a decimal point for a floating value equal to an integer.
    assert name in ("B", "C")
    integers = {"B": {"n", "null"}, "C": {"rank", "influences", "residualDf", "null"}}[name]

    def typed(value, field):
        if type(value) is dict:
            return {key: typed(item, key) for key, item in value.items()}
        if type(value) is list:
            return [typed(item, field) for item in value]
        if type(value) in (float, int):
            if field in integers:
                assert type(value) is int
                return value
            return float(value)
        return value

    return identity(typed(estimates, ""))


def examples():
    values = [
        {"value": 2},
        {"value": 2.0},
        {"value": -0.0},
        {"value": 0.0},
        {"n": 2**53, "values": [-3, -(2**53), 1.0, 5e-324, 1.7976931348623157e308]},
        {"groups": {"\U00010000": {"n": 5, "se": 0.0}, "\ue000": {"n": 3, "se": 0.5}}},
        {"nested": [False, None, True, {"empty": [], "t": 'Å & <K>\n\t\\" \u2028\u2029\u0000'}]},
        {"measure": {"logP": -138157.672427118, "p": None, "values": [{}, [], [1.1, -0.25]]}},
    ]
    for name in "BC":
        path = Path(__file__).resolve().parents[2] / "testdata/replay-8463f08" / (name + ".json")
        sample = json.loads(path.read_bytes())
        assert exported(name, sample["estimates"]) == sample["hashes"]["core"]
    items = [dict(input=canonical(item), core=identity(item)) for item in values]
    assert len(items) == len({s["core"] for s in items})
    return items


if __name__ == "__main__":
    print(json.dumps(examples(), indent=2))
