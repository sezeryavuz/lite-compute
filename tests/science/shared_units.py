"""Two synthetic length measurements use the same source label in each row."""

# SPDX-License-Identifier: Apache-2.0
import csv
import hashlib
import io
import json
from fractions import Fraction

SOURCE = b"""key,near,far,symbol
01,25,40,cm
02,0,12,cm
03,NA,500,mm
04,2,NA,m
05,0,0,mm
06,3500,4200,mm
07,10,20,m
08,75,120,cm
"""

# The label is evidence about the source. Both measurements in the new
# schema have the unit m. Neither pass can overwrite the label of the other.
EXPECTED = [
    ["01", "0.250", "0.400", "cm"],
    ["02", "0.000", "0.120", "cm"],
    ["03", None, "0.500", "mm"],
    ["04", "2.000", None, "m"],
    ["05", "0.000", "0.000", "mm"],
    ["06", "3.500", "4.200", "mm"],
    ["07", "10.000", "20.000", "m"],
    ["08", "0.750", "1.200", "cm"],
]
CHANGES = {"near": [1, 6, 8], "far": [1, 2, 3, 6, 8]}
LABELS = [1, 2, 3, 5, 6, 8]


def digest(x):
    raw = json.dumps(x, separators=(",", ":"), sort_keys=True).encode("ascii")
    return hashlib.sha256(raw).hexdigest()


def typed():
    count = len(EXPECTED)
    fields = ["id", "decimal", "decimal", "text"]
    return digest(dict(types=fields, chunks=[[0, count, digest(EXPECTED)]], rows=count))


def controls():
    reader = csv.DictReader(io.StringIO(SOURCE.decode("ascii")))
    totals = {"near": 0, "far": 0}
    differences = []
    effects = {key: [] for key in CHANGES}
    labels = []
    for index, (src, row) in enumerate(zip(reader, EXPECTED, strict=True), 1):
        key, *readings, symbol = row
        assert src["key"] == key and src["symbol"] == symbol
        divisor = {"cm": 100, "mm": 1000, "m": 1}[symbol]
        if divisor != 1:
            labels.append(index)
        for field, value in zip(totals, readings, strict=True):
            if src[field] == "NA":
                assert value is None
                continue
            physical = Fraction(int(src[field]), divisor)
            assert physical == Fraction(value)
            if physical != int(src[field]):
                effects[field].append(index)
            totals[field] += physical
        if None not in readings:
            differences.append(Fraction(readings[1]) - Fraction(readings[0]))
    assert labels == LABELS and effects == CHANGES
    assert totals == {"near": Fraction("16.50"), "far": Fraction("26.42")}
    assert differences == list(map(Fraction, ("0.15", "0.12", "0", "0.7", "10", "0.45")))
    print("Two lengths per source label, eight row identities, six paired differences", typed())


if __name__ == "__main__":
    controls()
