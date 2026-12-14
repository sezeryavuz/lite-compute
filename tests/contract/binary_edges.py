"""Compare preview and materialized fields to independently chosen IEEE-754 bit patterns."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import math
import struct

from ancestry import rows
from client import lab
from formats import col


def encoded():
    bits = [1, 2, 3, 2**52 - 1, 2**52, 2**52 + 1, 0x7FEFFFFFFFFFFFFF, 1 + 2**63]
    # Vary mantissas independently of parser output. Visit every finite
    # encoded exponent field, including the subnormal range.
    for exponent in range(2047):
        raw = hashlib.sha256(str(exponent).encode("ascii")).digest()[:8]
        pattern = int.from_bytes(raw, "big")
        bits.append((pattern & 0x800FFFFFFFFFFFFF) | (exponent << 52))
    return [struct.unpack(">d", struct.pack(">Q", v))[0] for v in bits]


def run(c):
    expected = encoded()
    assert len(set(expected)) == len(expected) and all(map(math.isfinite, expected))
    tokens = list(map(repr, expected))
    csv = ("x\n" + "\n".join(tokens) + "\n").encode()
    lines = ['{"x":' + s + "}" for s in tokens]
    schema = dict(format="csv", columns=[col("x", "float64", unit="1")], floatReview=True)
    typed = set()
    for name, raw in [
        ("csv", csv),
        ("tsv", csv),
        ("jsonl", "\n".join(lines).encode()),
        ("json", ("[" + ",".join(lines) + "]").encode()),
    ]:
        v = c.upload(c.dataset("Binary boundary"), raw, dict(schema, format=name))
        assert v["raw"]["sha256"] == hashlib.sha256(raw).hexdigest()
        table = v["table"]
        assert table["quality"]["binary64Distinct"]["x"] == len(expected)
        assert [float(s[0]).hex() for s in table["sample"]] == [q.hex() for q in expected[:12]]
        typed.add(table["typed"])
        seen = []
        for offset in range(0, len(expected), 200):
            page = rows(c, v, f"?offset={offset}&limit=200")
            seen.extend(float(entry["values"][0]) for entry in page["items"])
        for i, (want, got) in enumerate(zip(expected, seen, strict=True)):
            assert want.hex() == got.hex(), (name, i, want.hex(), got.hex())
        print(name, len(seen), "stored binary64 values matched the input bits", flush=True)
    assert len(typed) == 1
    d = c.dataset("Rounding counterexamples")
    for text, code in [
        ("1e-324", "FLOAT_RANGE"),
        ("1e-999", "FLOAT_RANGE"),
        ("1.8e308", "FLOAT_RANGE"),
        ("1e999", "FLOAT_RANGE"),
        ("1e-1000", "INVALID_DECIMAL"),
        ("1." + "0" * 127, "INVALID_DECIMAL"),
        ("5e-324\n6e-324", "COLLAPSED_VALUES"),
    ]:
        c.upload(d, ("x\n" + text + "\n").encode(), schema, bad=code)
    c.upload(d, b"x\n5e-324\n", dict(schema, floatReview=False), bad="FLOAT_REVIEW")
    exact = dict(format="csv", columns=[col("x", "decimal", unit="1", scale=38)])
    c.upload(d, b"x\n5e-324\n", exact, bad="INVALID_DECIMAL")
    print(
        "Overflow, underflow, exponent, length, collapsed values, explicit consent and precision checked"
    )


if __name__ == "__main__":
    with lab() as c:
        run(c)
