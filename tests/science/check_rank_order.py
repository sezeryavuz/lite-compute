"""Compare both signs and both approaches to a Spearman endpoint."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
from decimal import Decimal
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "workers"))
from common import Reject
from inference import centred_ranks, rank_association


def check():
    cases = json.loads((root / "testdata/rank-order.json").read_bytes())
    tested = rounded = 0
    for size, variants in cases.items():
        n = int(size)
        x = np.arange(1, n + 1, dtype=np.float64)
        left = centred_ranks(x, "CONSTANT")
        for change, ref in variants.items():
            y = x.copy()
            if change == "swapped":
                y[:2] = [2, 1]
            elif change == "tied":
                y[0] = 2
            else:
                assert change == "unchanged"
            for sign in [1, -1]:
                result = rank_association(left, centred_ranks(sign * y, "CONSTANT"))
                target = sign * float(Decimal(ref["rho"]))
                imperfect = not ref["perfect"]
                assert result["estimate"] == target
                assert result["orderComparison"] == ("same" if sign == 1 else "reversed")
                assert result["differentRanks"] == (2 if imperfect else 0)
                flagged = result.get("roundedToBoundary", False)
                assert flagged == (imperfect and abs(target) == 1)
                tested += 1
                rounded += int(flagged)
    try:
        centred_ranks(np.full(5, 1.0), "CONSTANT")
    except Reject as exc:
        assert exc.error["code"] == "CONSTANT"
    else:
        raise AssertionError("Constant ranks accepted")
    # Match ties exactly, including zero correlation with a symmetric vector.
    a = centred_ranks([3, 3, 2, 2, 1, 1], "CONSTANT")
    b = centred_ranks([0, 1, 1, 0, 1, 0], "CONSTANT")
    c = centred_ranks([1, 1, 2, 2, 3, 3], "CONSTANT")
    null = rank_association(a, b)
    assert null["estimate"] == 0 and null["differentRanks"] == 6
    for pair, sign in [(a, 1), (c, -1)]:
        answer = rank_association(a, pair)
        assert answer["estimate"] == sign and answer["differentRanks"] == 0
        assert "roundedToBoundary" not in answer
    assert tested == 54
    print(tested, "rank pairs,", rounded, "rounded endpoints, exact ties, zero and constant checked")


if __name__ == "__main__":
    check()
