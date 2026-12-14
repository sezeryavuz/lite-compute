"""Three means, a tied boundary and two F tails with known numerator df."""

# SPDX-License-Identifier: Apache-2.0
import math
from fractions import Fraction as Q
from itertools import combinations

from contrast_changes import critical, estimate
from domain import close, col, independent, method_id
from summary_examples import pair

title = "Three sensor batches"
methods = ("anova", "welch_anova", "kruskal")
labels = ["A", "__proto__", "C"]
fields = [col("id", "id"), col("batch", "text"), col("y", "int64", unit="m")]


# Three successive sets of five observations. Revising the 11 to
# 10 makes a tied pair at the last boundary between groups.
def rows(revise=False, renamed=False):
    return [
        (i, "C " if renamed and i >= 11 else labels[(i - 1) // 5], 10 if revise and i == 11 else i)
        for i in range(1, 16)
    ]


def choice(kind):
    args = dict(
        method=method_id(kind),
        design=independent,
        group="batch",
        response="y",
        missing="stop",
        floatReview=True,
        family="Batch comparison",
    )
    if kind == "anova":
        args["commonVariance"] = True
    return args


def target(i):
    # Last mean moves from 13 to 64/5. SS from its mean grows by
    # (10-13)^2-(11-13)^2-5*(1/5)^2 = 24/5.
    means = [3, 8, 13 - i * Q(1, 5)]
    variances = [Q(5, 2), Q(5, 2), Q(5, 2) + i * Q(6, 5)]
    limits = [
        [float(m) + sign * critical(4) * math.sqrt(v / 5) for sign in (-1, 1)]
        for m, v in zip(means, variances, strict=True)
    ]

    # Use only differences between group means in both quadratic forms.
    def ss(w):
        return sum(w[a] * w[b] * (means[a] - means[b]) ** 2 for a, b in combinations(range(3), 2)) / sum(
            w
        )

    pooled = ss([Q(5)] * 3)
    within = 4 * sum(variances)
    f = pooled * 6 / within
    eta = pooled / (pooled + within)
    weights = [5 / v for v in variances]
    t = (1 + sum(w * w for w in weights) / sum(weights) ** 2) / 4
    df = 8 / (3 * t)
    welch = ss(weights) / (2 + t / 2)

    # For F with 2 numerator df the survival integral reduces to a single power.
    def tail(value, df2):
        return (1 + 2 * float(value) / float(df2)) ** (-float(df2) / 2)

    # Pooled rank sums (15,40,65) become (15,40.5,64.5).
    tie = 1 - i * Q(6, 15**3 - 15)
    ranks = [15, 40 + i * Q(1, 2), 65 - i * Q(1, 2)]
    h = (sum(x * x for x in ranks) / 100 - 48) / tie
    return dict(
        anova=list(map(float, (f, 2, 12, tail(f, 12), eta))),
        welch_anova=list(map(float, (welch, 2, df, tail(welch, df)))),
        kruskal=list(map(float, (h, 2, tie, math.exp(-float(h) / 2)))),
        means=list(map(float, means)),
        variances=list(map(float, variances)),
        limits=limits,
    )


def check(run, method, i):
    e = estimate(run)
    expected = target(i)
    assert run["result"]["counts"] == dict(total=15, selected=15, used=15)
    if method == "kruskal":
        result = [e[k] for k in ("statistic", "df", "tieCorrection", "p")]
        assert e["groups"] == dict.fromkeys(labels, 5)
    else:
        result = [e[k] for k in ("statistic", "df1", "df2", "p")]
        if method == "anova":
            result.append(e["etaSquared"])
        else:
            assert "etaSquared" not in e
        for j, key in enumerate(labels):
            s = e["groups"][key]
            assert s["n"] == 5
            close(
                [s["mean"], s["variance"], s["interval"]],
                [expected[k][j] for k in ("means", "variances", "limits")],
            )
    close(result, expected[method])


def study(c):
    versions = pair(c, title, fields, rows(), rows(True))
    saved = {}
    for kind in methods:
        saved[kind] = [c.fit(v, choice(kind)) for v in versions]
        for i, run in enumerate(saved[kind]):
            check(run, kind, i)
    raw = "id,batch,y\n" + "".join(f"{i},{arm},{x}\n" for i, arm, x in rows(True, True))
    changed = c.upload(
        versions[1]["dataset"],
        raw.encode(),
        dict(format="csv", columns=fields, floatReview=True),
        parent=versions[1]["id"],
    )
    other = c.fit(changed, choice("welch_anova"))
    close(estimate(other)["statistic"], target(1)["welch_anova"][0])
    return saved, other


# Integer spacing at 2^52 is exactly one. A shift of -1/5 in the last
# group mean disappears from an absolute binary64 display. The offsets
# from the first observation still expose both that change and the limits.
translated_title = "Temperature offsets"
base = 2**52


def translated(c):
    cols = [*fields[:2], col("y", "int64", unit="°C")]
    versions = pair(
        c,
        translated_title,
        cols,
        *[[(key, g, base + y) for key, g, y in rows(edit)] for edit in (False, True)],
    )
    runs = [c.fit(v, choice("welch_anova")) for v in versions]
    for i, run in enumerate(runs):
        e = estimate(run)
        assert e["workingOrigin"] == base + 1 and e["groups"]["C"]["mean"] == base + 13
        expected = target(i)
        close(e["statistic"], expected["welch_anova"][0])
        for j, key in enumerate(labels):
            group = e["groups"][key]
            close(group["meanFromOrigin"], expected["means"][j] - 1)
            close(group["intervalFromOrigin"], [v - 1 for v in expected["limits"][j]])
    return runs
