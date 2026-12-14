"""Check a sorted vector without sharing the deviation algorithm with the reference."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tracemalloc
from array import array
from fractions import Fraction as Q
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "tests/science"), str(root / "workers")]
from common import Reject
from order_limits import cases, edges, evenly_spaced
from reductions import Ordered, as_number, inside_edge
from reference_order_statistics import quantile


def check():
    count = cuts = 0
    for sample, centre, mad in cases():
        vector = Ordered(array("d", sample))
        actual = vector.quantile(0.5)
        assert actual == centre and vector.mad(actual) == mad
        for p in (0, 0.125, 0.25, 0.75, 0.875, 1):
            assert vector.quantile(p) == quantile(sample, Q(p))
        count += 1
    for cut, lower, upper in edges():
        assert inside_edge(cut, True) == lower
        assert inside_edge(cut, False) == upper
        cuts += 1
    assert count == 11439 and cuts == 160
    for x in [Q(1, 2**1075), Q(2**1024)]:
        for sign in [1, -1]:
            try:
                as_number(sign * x)
            except Reject as exc:
                assert exc.error["code"] == "NUMERICAL_FAILURE"
            else:
                raise AssertionError("Unrepresentable result accepted")
    try:
        Ordered([])
    except Reject as exc:
        assert exc.error["code"] == "ROW_COUNT"
    else:
        raise AssertionError("Empty sample accepted")
    n = 1000000
    expected = evenly_spaced(n)
    values = array("d", range(1, n + 1))
    tracemalloc.start()
    try:
        v = Ordered(values)
        middle = v.quantile(0.5)
        assert middle == expected["median"] and v.mad(middle) == expected["mad"]
        assert v.quantile(0.75) - v.quantile(0.25) == expected["iqr"]
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 256 * 1024
    print(
        count,
        "samples,",
        cuts,
        "fences, four range errors, empty and one million sorted values,",
        peak,
        "extra traced bytes",
    )


if __name__ == "__main__":
    check()
