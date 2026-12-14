"""Inspect a matrix with an exact reversal, one swap and one merged rank."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

from client import Client, service
from domain import col, method_id, source

targets = json.loads((Path(__file__).resolve().parents[2] / "testdata/rank-order.json").read_bytes())
spec = {
    "xneg": ("unchanged", -1),
    "xswap": ("swapped", 1),
    "xtie": ("tied", 1),
    "negswap": ("swapped", -1),
    "negtie": ("tied", -1),
    "swaptie": ("tied", 1),
}


def study(c, n, method=None):
    names = ["x", "neg", "swap", "tie"]
    rows = ((i, -i, 3 - i if i <= 2 else i, max(2, i)) for i in range(1, n + 1))
    v = source(c, rows, [col(k, "int64", unit="1") for k in names])
    run = c.fit(v, dict(method=method or method_id("spearman"), floatReview=True, columns=names))
    return v, run


def inspect(run, n):
    result = run["result"]
    assert result["counts"] == dict(total=n, selected=n, used=n)
    assert [v["coordinates"] for v in result["diagnostics"][:2]] == [[1, n, 2, 1.5], [2, n - 1, 1, 1.5]]
    pairs = result["estimates"]["pairs"]
    assert [p["left"] + p["right"] for p in pairs] == list(spec)
    failures = []
    for pair, (key, sign) in zip(pairs, spec.values(), strict=True):
        case = targets[str(n)][key]
        value = pair["estimate"]
        wanted = sign * float(Decimal(case["rho"]))
        assert abs(value - wanted) <= 1e-12 + 1e-10 * abs(wanted)
        assert pair["ties"] == [0, int(key == "tied")] and "p" not in pair
        assert pair["differentRanks"] == (0 if case["perfect"] else 2)
        assert pair["orderComparison"] == ("same" if sign == 1 else "reversed")
        warn = pair.get("roundedToBoundary", False)
        print(n, pair["left"], pair["right"], format(value, ".17g"), warn, flush=True)
        if (abs(value) == 1 and not warn) != case["perfect"] or warn and abs(value) != 1:
            failures.append((pair["left"], pair["right"], value, warn))
    assert not failures, failures
    assert ("ROUNDED_CORRELATION" in result["warnings"]) == any(
        p.get("roundedToBoundary", False) for p in pairs
    )


if __name__ == "__main__":
    profile = sys.argv[2] if len(sys.argv) == 3 else "small"
    n = {"small": 150000, "laptop": 250000, "large": 1000000}[profile]
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-rank-order-") as root:
        with service(Path(root) / "lab", profile=profile) as (host, code, _):
            c = Client(host, code, timeout=480)
            v, run = study(c, n)
            inspect(run, n)
            repeat = c.replay(v, c.export(run))
            assert repeat["result"]["hashes"] == run["result"]["hashes"]
            print(n, "common ranks and six positive or negative pairs replayed exactly")
