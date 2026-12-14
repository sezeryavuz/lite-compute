"""Hand contrasts, permutations and closed-form tails for changes in eligibility."""

# SPDX-License-Identifier: Apache-2.0
import math
from itertools import combinations, product

from domain import close, col, independent, method_id
from summary_examples import pair

independent_title = "Independent ordering"
paired_title = "Four complete visits"
large_title = "Twenty independent samples per arm"
trim_title = "One extreme observation"
reference_title = "A specified value"
columns = [col("id", "id"), col("arm", "text"), col("y", "int64", unit="m")]
simple = [col("id", "id"), col("y", "int64", unit="m")]
request = dict(floatReview=True, design=independent, response="y")
arms = dict(request, group="arm", contrast=["A", "B"])
visits = dict(arms, design=dict(independent, kind="paired", visit="arm"))


def recipe(name, options, **extra):
    return dict(options, method=method_id(name), **extra)


def t_tail(t, df):
    # At 3 df use the trigonometric integral. At even df, u=t/sqrt(df+t^2)
    # leaves the polynomial (1-u^2)^(df/2-1) on the unit interval.
    x = abs(t)
    if df == 3:
        return 1 - 2 / math.pi * (math.atan(x / math.sqrt(3)) + x * math.sqrt(3) / (x * x + 3))
    assert df in (4, 10)

    def integral(u):
        return math.fsum(
            (-1) ** j * math.comb(df // 2 - 1, j) * u ** (2 * j + 1) / (2 * j + 1) for j in range(df // 2)
        )

    return 1 - integral(x / math.sqrt(x * x + df)) / integral(1)


def critical(df):
    lo, hi = 0.0, 5.0
    for _ in range(64):
        mid = (lo + hi) / 2
        if t_tail(mid, df) > 0.05:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def profile(mean, se, df):
    width = critical(df) * se
    return [mean, se, df, mean / se, t_tail(mean / se, df), mean - width, mean + width]


def estimate(run):
    return run["result"]["estimates"]


def verify_t(run, target):
    e = estimate(run)
    assert e["confidence"] == 0.95 and e["unit"] == "m"
    close([e["estimate"], e["se"], e["df"], e["statistic"], e["p"], *e["interval"]], target)


def sample(first, second):
    return [(i, "A", x) for i, x in enumerate(first)] + [(100 + i, "B", x) for i, x in enumerate(second)]


def ranks(c):
    versions = pair(
        c, independent_title, columns, sample([1, 2, 3], [4, 5, 6]), sample([1, 2, 4], [4, 5, 6])
    )
    fit = recipe("mann_whitney", arms)
    saved = [c.fit(v, fit) for v in versions]
    a, b = map(estimate, saved)
    # Of the 20 allocations, two separate the samples completely.
    distribution = [sum(pos) - 6 for pos in combinations(range(1, 7), 3)]
    extreme = sum(u in (0, 9) for u in distribution)
    assert (extreme, len(distribution)) == (2, 20)
    close([a["statistic"], a["estimate"], a["p"]], [0, 0, extreme / 20])
    close([b["statistic"], b["estimate"]], [0.5, 1 / 18])
    assert a["calculation"] == "exact" and a["ties"] == 0
    assert b["ties"] == 1 and b["p"] is None and b["calculation"] is None
    reverse = c.fit(versions[1], dict(fit, contrast=["B", "A"]))
    close(estimate(reverse)["estimate"], 17 / 18)
    return saved, reverse


def asymptotic(c):
    # All observations of A are below all observations of B. Moving
    # one A onto the lowest B creates one tie in forty observations.
    a, b = list(range(20)), list(range(20, 40))
    versions = pair(c, large_title, columns, sample(a, b), sample(a[:-1] + [20], b))
    r = recipe("mann_whitney", arms)
    saved = [c.fit(v, r) for v in versions]
    for i, run in enumerate(saved):
        e = estimate(run)
        assert e["calculation"] == "asymptotic" and e["ties"] == i
        # One tied pair replaces adjacent ranks by the midrank,
        # reducing the sum of squared deviations by 1/2.
        variance = 400 / 12 * (41 - i * 6 / (40 * 39))
        z = (200 - i * 0.5) / math.sqrt(variance)
        close([e["estimate"], e["p"]], [i / 800, math.erfc(z / math.sqrt(2))])
    fewer = c.fit(
        versions[0], dict(r, where=[dict(column="y", op="gt", value="0", unit="m")], exploratory=True)
    )
    e = estimate(fewer)
    assert e["groups"]["A"]["n"] == 19 and e["p"] is None and e["calculation"] is None
    return saved, fewer


def paired(c):
    def rows(last):
        return [(i, g, x) for i, y in enumerate((2, 3, 4, last)) for g, x in (("A", y), ("B", 1))]

    versions = pair(c, paired_title, columns, rows(5), rows(1))
    test = recipe("paired", visits)
    means = [c.fit(v, test) for v in versions]
    for i, run in enumerate(means):
        # Differences (1,2,3,4) and (1,2,3,0) both have SS=5.
        verify_t(run, profile(2.5 - i, math.sqrt(5 / 12), 3))
        close(estimate(run)["dz"], (2.5 - i) / math.sqrt(5 / 3))
    wilcox = recipe("signed_rank", visits, precision=0, symmetry=True)
    saved = [c.fit(v, wilcox) for v in versions]
    original, revised = map(estimate, saved)
    distribution = [sum(s * i for i, s in enumerate(signs, 1)) for signs in product((-1, 1), repeat=4)]
    close(original["p"], sum(abs(t) == 10 for t in distribution) / 16)
    assert original["calculation"] == "exact" and original["positiveRank"] == 10
    assert original["estimate"] == revised["estimate"] == 1
    assert revised["positiveRank"] == 6 and revised["zeros"] == 1 and revised["p"] is None
    precise = c.fit(versions[1], dict(wilcox, precision=1))
    return means, saved, precise


def one(c):
    rows = list(enumerate((2, 3, 4, 5)))
    versions = pair(c, reference_title, simple, rows, rows[:3] + [(3, 1)])
    test = recipe("one", request, null="1", nullUnit="m")
    saved = [c.fit(v, test) for v in versions]
    for i, run in enumerate(saved):
        verify_t(run, profile(2.5 - i, math.sqrt(5 / 12), 3))
    changed = c.fit(versions[1], dict(test, null="2"))
    verify_t(changed, profile(0.5, math.sqrt(5 / 12), 3))
    return saved, changed


def trim(c):
    seq = list(range(1, 11))
    versions = pair(c, trim_title, columns, sample(seq, seq), sample(seq[:-1] + [0], seq))
    saved = [c.fit(v, recipe("yuen", arms)) for v in versions]
    for i, run in enumerate(saved):
        # The correction translates the six central observations by
        # -1. Both winsorized sums of squares stay at 85/2.
        verify_t(run, profile(-i, math.sqrt(85 / 30), 10))
        e = estimate(run)
        assert e["trimmedMeans"] == [5.5 - i, 5.5] and e["effectiveSizes"] == [6, 6]
    return saved
