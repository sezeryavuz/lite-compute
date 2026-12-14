"""Compare the numerical worker to the frozen rational rank partitions."""

# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "workers"), str(Path(__file__).resolve().parent)]
from common import Reject
from inference import kruskal_ranks
from rank_partitions import examples, freeze, reference


def check():
    assert freeze() == (root / "testdata/rank-partitions.sha256").read_text().strip()
    count = 0
    for groups in examples():
        h, correction = reference(groups)
        expected = float(h), float(correction), correction < 1
        for order in (groups, [g[::-1] for g in groups[::-1]], [[-x for x in g] for g in groups]):
            assert kruskal_ranks(order) == expected
            count += 1
    # At the large profile's vector limit a squared group sum exceeds
    # int64. All variation lies between the groups. Half the observations
    # are high, so H = n-1 and C = 3n² / (4(n²-1)).
    n = 1_000_000
    groups = [np.zeros(n // 2), np.ones(n // 4), np.ones(n // 4)]
    assert kruskal_ranks(groups) == (n - 1, 3 * n**2 / (4 * (n**2 - 1)), True)
    for data, code in (
        ([[1] * 5] * 3, "ALL_TIED"),
        ([np.zeros(2_097_153, dtype=np.int8)], "NUMERICAL_FAILURE"),
    ):
        try:
            kruskal_ranks(data)
        except Reject as exc:
            assert exc.error["code"] == code
        else:
            raise AssertionError("unavailable statistic accepted")
    assert count == 1164
    print(count, "rank permutations, a million entries, constant ranks and overflow guard checked")


if __name__ == "__main__":
    check()
