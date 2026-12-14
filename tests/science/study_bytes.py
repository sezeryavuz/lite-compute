"""Regenerate benchmark input fingerprints independently of the timed client."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from pathlib import Path

fixtures = Path(__file__).resolve().parents[2] / "web/examples"


def input_bytes(name):
    if name in ("A", "B"):
        yield (fixtures / {"A": "motion.csv", "B": "assay.csv"}[name]).read_bytes()
    elif name in ("C", "C64"):
        # Explicit response cells for the full 2-by-2-by-2 design.
        cells = ("-1,-1,10", "-1,-1,12", "-1,1,4", "-1,1,6", "1,-1,14", "1,-1,16", "1,1,8", "1,1,10")
        pad = 60 if name == "C64" else 0
        extra = "".join(f",pad{n + 4}" for n in range(pad))
        yield ("sample,x,z,y" + extra + "\n").encode()
        rest = ",1" * pad + "\n"
        for block in range(15000):
            for i, triple in enumerate(cells, 1):
                yield (str(block * 8 + i) + "," + triple + rest).encode()
    else:
        assert name in ("legacy", "near-limit")
        width = 8 if name == "legacy" else 16
        yield (",".join(f"field{n + 1}" for n in range(width)) + "\n").encode()
        for i in range(50000):
            x, y = str(i), str(i + i + (0, 1, 2)[i % 3])
            if width == 8:
                fields = [x, y] + [x] * 6
            else:
                x, y = x.zfill(9), y.zfill(9)
                fields = [x + ".0", y + ".0", x + ".0"] + [x] * 13
            yield (",".join(fields) + "\n").encode()


def measure(name):
    n = 0
    digest = hashlib.sha256()
    for b in input_bytes(name):
        digest.update(b)
        n += len(b)
    return dict(size=n, source=digest.hexdigest())


if __name__ == "__main__":
    print(json.dumps({k: measure(k) for k in ("A", "B", "legacy", "near-limit", "C", "C64")}, indent=2))
