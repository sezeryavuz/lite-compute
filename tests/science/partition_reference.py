# SPDX-License-Identifier: Apache-2.0
"""Analytic cut positions for a single column. Do not import the production reader."""

import json
from hashlib import sha256


def digest(obj):
    data = json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return sha256(data).hexdigest()


def expected(groups):
    chunks = [[i, len(group), digest(group)] for i, group in enumerate(groups)]
    rows = sum(map(len, groups))
    return {
        "rows": rows,
        "ends": [sum(map(len, groups[:i])) for i in range(1, len(groups) + 1)],
        "bytes": [
            len(json.dumps(g, ensure_ascii=False, separators=(",", ":")).encode()) - len(g) - 1
            for g in groups
        ],
        "hash": digest({"types": ["text"], "rows": rows, "chunks": chunks}),
    }


# In the canonical row, the brackets and quotes add four bytes. Measure
# the sum of row payloads. The enclosing array syntax is only for hashing.
short = ["y"]
full = ["x" * (2**20 - 4)]
unicode_row = ["é" * 1022]
edge = ["a" * 2045]

fixtures = {
    "rows": expected([[short] * 8192, [short]]),
    "bytes": expected([[full] * 8, [short]]),
    "utf8": expected([[unicode_row] * 4096, [short]]),
    "one-over": expected([[unicode_row] * 4095, [edge, short]]),
}
assert fixtures["utf8"]["bytes"] == [8388608, 5]
assert fixtures["one-over"]["bytes"] == [8386560, 2054]
print(json.dumps(fixtures, indent=2))
