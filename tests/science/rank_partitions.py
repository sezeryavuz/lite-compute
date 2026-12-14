"""Freeze exact rank-sum and tie factors for small and unequal groups."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from collections import Counter
from fractions import Fraction
from itertools import chain, product


def examples():
    sizes = [5, 6, 7]
    for positives in product(*(range(n + 1) for n in sizes)):
        if 0 < sum(positives) < sum(sizes):
            yield [[0] * (n - count) + [1] * count for n, count in zip(sizes, positives, strict=True)]
    for k in range(3, 21):
        yield [[((17 * i + 7 * j) % (k + 1)) - 3 for j in range(5 + i % 7)] for i in range(k)]
        yield [[-i * 100 - j for j in range(5 + i % 7)] for i in range(k)]
        yield [[-(10**12), -(10**12), 10, 10**10, 10**10, i] for i in range(k)]


def reference(groups):
    # Use the conventional uncentred rank-sum identity with rational arithmetic.
    # The correction comes from multiplicities without evaluating rank variance.
    frequencies = Counter(chain.from_iterable(groups))
    ranks = {}
    first = 1
    for x in sorted(frequencies):
        final = first + frequencies[x] - 1
        ranks[x] = Fraction(first + final, 2)
        first = final + 1
    n = first - 1
    raw = sum(sum(ranks[x] for x in g) ** 2 / len(g) for g in groups)
    h = 12 * raw / (n * (n + 1)) - 3 * (n + 1)
    correction = 1 - Fraction(sum(m**3 - m for m in frequencies.values()), n**3 - n)
    return h / correction, correction


def freeze():
    accumulator = hashlib.sha256()
    count = 0
    for groups in examples():
        statistic, correction = reference(groups)
        assert 0 <= statistic <= sum(map(len, groups)) - 1 and 0 < correction <= 1
        record = [groups, str(statistic), str(correction)]
        accumulator.update((json.dumps(record, separators=(",", ":")) + "\n").encode())
        count += 1
    assert count == 388
    return accumulator.hexdigest()


if __name__ == "__main__":
    print(freeze())
