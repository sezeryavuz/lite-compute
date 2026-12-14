# SPDX-License-Identifier: Apache-2.0
"""Integer cutoffs for reviewed binary64 parameters and targets."""

import math

from common import need

MAX_STEPS = 3_000_000
MAX_COUNT = 2**53


class Uncertain(Exception):
    """A rounding interval overlapped the next jump."""


def exact_binomial(n, a, b, targets):
    # The common denominator is a power of two. Walk the masses once
    # in ascending order, keeping a single exact cumulative numerator.
    denominator = b**n
    weight = cumulative = (b - a) ** n
    k = 0
    result = {}
    for p in targets:
        num, den = p.as_integer_ratio()
        threshold = (num * denominator + den - 1) // den
        while cumulative < threshold:
            weight = weight * (n - k) * a // ((k + 1) * (b - a))
            k += 1
            cumulative += weight
        result[p] = k
    return result


def walk(n, a, b, mode, scale, direction, visit=None):
    """Accumulate a lower sum on one side of the mode and bound its error.

    n=None selects Poisson. Each outward ratio is at most one and the
    ratios decrease. Flooring at step j therefore loses less than j units
    in that mass. At the first zero the remaining series is bounded by
    j / (1 - ratio), including the omitted mass at this step.
    """
    total = 0
    k, weight = mode, scale
    for step in range(1, MAX_STEPS + 1):
        if direction < 0:
            if k == 0:
                return total, step * step
            if n is None:
                x, y = k * b, a
            else:
                x, y = k * (b - a), (n - k + 1) * a
        else:
            if k == n:
                return total, step * step
            if n is None:
                x, y = a, (k + 1) * b
            else:
                x, y = (n - k) * a, (k + 1) * (b - a)
        k += direction
        weight = weight * x // y
        if not weight:
            return total, step * step + (step * y + y - x - 1) // (y - x)
        total += weight
        if visit is not None and visit(k, weight):
            return total, step * step
    need(False, "NUMERICAL_FAILURE", "The count distribution exceeded the bounded summation work.")


def bounded(n, a, b, targets, bits):
    # Only a running sum and O(number of targets) pending decisions are
    # needed, even for a billion trials. The second pass locates the jumps.
    scale = 1 << bits
    mode = a // b if n is None else ((n + 1) * a) // b
    need(mode <= MAX_COUNT, "NUMERICAL_FAILURE", "The mode exceeds exact count precision.")
    low, low_error = walk(n, a, b, mode, scale, -1)
    high, high_error = walk(n, a, b, mode, scale, 1)
    total = low + scale + high
    error = low_error + high_error
    result = {}
    left, right = [], []

    def certify(p, k, before, through):
        # For cumulative lower sum C the true CDF lies in
        # [C/(total+error), (C+error)/total]. Require F(k-1)<p<=F(k).
        num, den = p.as_integer_ratio()
        if (before + error) * den >= num * total or through * den < num * (total + error):
            raise Uncertain
        need(k <= MAX_COUNT, "NUMERICAL_FAILURE", "The cutoff exceeds exact count precision.")
        result[p] = k

    for p in targets:
        num, den = p.as_integer_ratio()
        threshold = (num * total + den - 1) // den
        if threshold <= low:
            left.append((threshold, p))
        elif threshold > low + scale:
            right.append((threshold, p))
        else:
            certify(p, mode, low, low + scale)

    cursor = low

    def descend(k, weight):
        nonlocal cursor
        prior = cursor - weight
        while left and left[-1][0] > prior:
            certify(left.pop()[1], k, prior, cursor)
        cursor = prior
        return not left

    def ascend(k, weight):
        nonlocal cursor
        through = cursor + weight
        while right and right[-1][0] <= through:
            certify(right.pop()[1], k, cursor, through)
        cursor = through
        return not right

    if left:
        walk(n, a, b, mode, scale, -1, descend)
    if right:
        right.reverse()
        cursor = low + scale
        walk(n, a, b, mode, scale, 1, ascend)
    if left or right:
        raise Uncertain
    return result


def quantiles(family, params, probabilities):
    values = [float(x) for x in probabilities]
    targets = sorted(set(values))
    n = int(params[0]) if family == "binom" else None
    a, b = float(params[-1]).as_integer_ratio()
    if n is not None:
        if a == 0 or a == b:
            return [0 if a == 0 else n] * len(values)
        if n <= 8192 and n * (b.bit_length() - 1) <= 65536:
            answers = exact_binomial(n, a, b, targets)
            return [answers[p] for p in values]
    answers = {}
    if n is not None and 2 * a == b and 0.5 in targets:
        # With odd n the requested probability lies exactly on a jump.
        answers[0.5] = n // 2
        targets.remove(0.5)
    if targets:
        bits = max(192, 160 - math.frexp(targets[0])[1])
        for precision in (bits, bits + 256):
            try:
                answers.update(bounded(n, a, b, targets, precision))
                break
            except Uncertain:
                continue
        else:
            need(False, "NUMERICAL_FAILURE", "Unable to distinguish adjacent count cutoffs.")
    return [answers[p] for p in values]
