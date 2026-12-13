"""Independent ordered and grouped hashes for the synthetic, padded integer table."""

# SPDX-License-Identifier: Apache-2.0
import json
import struct
import sys
from hashlib import sha256


def digest(value):
    b = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return sha256(b).hexdigest()


class Ordered:
    def __init__(self, types):
        self.types = types
        self.batch = []
        self.chunks = []
        self.rows = 0

    def accept(self, row):
        self.rows += 1
        self.batch.append(row)
        if len(self.batch) == 8192:
            self.flush()

    def flush(self):
        if self.batch:
            self.chunks.append([len(self.chunks), len(self.batch), digest(self.batch)])
            self.batch.clear()

    def result(self):
        self.flush()
        return {
            "rows": self.rows,
            "typed": digest(dict(types=self.types, rows=self.rows, chunks=self.chunks)),
        }


def oracle(n, width):
    types = ["int64"] * width
    source = Ordered(types)
    filtered = Ordered(types)
    ordered = Ordered(types)
    grouped = Ordered(["int64", "float64"])
    # Sum the arithmetic progression for each group independently of traversal.
    for k in range(100):
        m = n // 100
        total = m * (n - k) - 50 * m * (m - 1)
        grouped.accept([str(k), {"f64": struct.pack(">d", float(total)).hex()}])
    # Generate by measurement value, not by file ordinal.
    pads = [37 * j for j in range(width - 2)]

    def values(value):
        return [str((n - value) % 100), str(value)] + [str((value + offset) % 100000) for offset in pads]

    for value in range(n, 0, -1):
        row = values(value)
        source.accept(row)
        if int(row[0]) == 49:
            filtered.accept(row)
    for value in range(1, n + 1):
        ordered.accept(values(value))
    return dict(
        validate=source.result(), filter=filtered.result(), sort=ordered.result(), group=grouped.result()
    )


if __name__ == "__main__":
    large = "--large" in sys.argv
    print(json.dumps(oracle(10000000, 40) if large else oracle(1500000, 20), indent=2))
