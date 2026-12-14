"""Independent targets for a one-reading edit and a single changed hypothesis."""

# SPDX-License-Identifier: Apache-2.0
import math

from domain import col, method_id
from family_probabilities import specs

label = "<b>A</b>"
hidden = label + " "
question = "<b>Visit</b>"
smallest = 2.0**-1074
origin = 2**52
title = "Describing temperatures"
family_title = "Three hypotheses"


def pair(c, title, fields, before, after):
    dataset = c.dataset(title)
    header = ",".join(field["name"] for field in fields) + "\n"
    schema = dict(format="csv", columns=fields, floatReview=True)

    def upload(rows, parent=""):
        raw = header + "".join(",".join(map(str, row)) + "\n" for row in rows)
        return c.upload(dataset, raw.encode(), schema, parent=parent)

    earlier = upload(before)
    return earlier, upload(after, earlier["id"])


def temperatures(c):
    fields = [col("group", "text"), col("y", "int64", unit="°C")]

    def sample(last):
        return [(label, y) for y in (1, 2, 3, 4, last)] + [(hidden, 9), ("__proto__", 7)]

    a, b = pair(c, title, fields, sample(5), sample(15))
    request = dict(method=method_id("describe"), response="y", group="group", floatReview=True)
    saved = [c.fit(v, request) for v in (a, b)]
    for i, run in enumerate(saved):
        e = run["result"]["estimates"]
        assert (e["unit"], e["spreadUnit"], e["varianceUnit"]) == ("°C", "deltaC", "deltaC^2")
        g = e["groups"]
        assert g[hidden]["n"] == 1 and g[hidden]["sd"] is None and g[hidden]["mean"] == 9
        assert g["__proto__"]["n"] == 1 and g["__proto__"]["variance"] is None
        t = g[label]
        assert t["n"] == 5 and t["sum"] is None and t["mean"] == [3, 5][i]
        assert (t["q1"], t["median"], t["q3"], t["iqr"], t["mad"]) == (2, 3, 4, 2, 1)
        # Squared deviations sum to 4+1+0+1+4 or 16+9+4+1+100.
        assert t["sd"] == math.sqrt([10, 130][i] / 4)
        assert t["outside"] == i and (t["lowerFence"], t["upperFence"]) == (-1, 7)
    short = dict(request, where=[dict(column="group", op="eq", value=label)])
    subset = c.fit(b, short)
    assert subset["result"]["counts"]["used"] == 5
    divisor = c.fit(b, dict(request, ddof=0))
    moment = dict(request, method=method_id("moments"))
    return saved, subset, divisor, [c.fit(v, moment) for v in (a, b)]


def nearby(c):
    fields = [col("y", "int64", unit="m")]

    def series(second):
        return [(origin + i,) for i in (0, second, 2, 3)]

    versions = pair(c, "Nearby positions", fields, series(1), series(2))
    runs = [
        c.fit(v, dict(method=method_id("describe"), response="y", floatReview=True)) for v in versions
    ]
    for i, r in enumerate(runs):
        g = r["result"]["estimates"]["groups"]["all"]
        # The two absolute medians round to the same binary64 integer.
        assert g["median"] == origin + 2 and g["relative"]["origin"] == origin
        assert g["relative"]["median"] == [1.5, 2][i]
        assert g["iqr"] == [1.5, 0.75][i] and g["outside"] == i
    return runs


def hypotheses(c):
    fields = [col("prob", "float64", unit="1")]

    def series(other):
        return [(smallest,), (other,), (1,)]

    versions = pair(c, family_title, fields, series(smallest), series(0.25))
    ids = [question, question + " B", "Third"]

    def recipe(method):
        return dict(specs(method_id(method), 3), hypotheses=ids)

    bh, holm = ([c.fit(v, recipe(method)) for v in versions] for method in ("bh", "holm"))
    for i, run in enumerate(bh):
        e = run["result"]["estimates"]
        assert e["ids"] == ids and e["adjusted"] == [None, [None, 0.375][i], 1]
        assert e["logAdjusted"][2] is None
        for j in range(2 - i):
            # With the tie, ranks 1 and 2 take 3/2 times the smallest input.
            # Without it the first rank takes 3 times the same input.
            assert abs(e["logAdjusted"][j] - (math.log([1.5, 3][i]) - 1074 * math.log(2))) <= 1e-6
        h = holm[i]["result"]["estimates"]
        assert h["adjusted"] == [3 * smallest, [3 * smallest, 0.5][i], 1]
    swapped = c.fit(versions[1], dict(recipe("bh"), hypotheses=ids[::-1]))
    return bh, holm, swapped


def full_family(c):
    from families import marginal

    fields = [
        col("prob", "float64", unit="1"),
        col("low", "int64", unit="m"),
        col("high", "int64", unit="m"),
    ]
    # The final rank controls all equal inputs. Only the last supplied
    # interval changes. The endpoints have no role in the adjustment.
    first = [(0.125, -1, 1)] * 1000
    second = [(0.25, -1, 1)] * 999 + [(0.25, -1, 2)]
    versions = pair(c, "Full family", fields, first, second)
    recipe = dict(specs(method_id("bh"), 1000), marginal=marginal, dependence="positive")
    runs = [c.fit(v, recipe) for v in versions]
    for i, run in enumerate(runs):
        e = run["result"]["estimates"]
        assert e["adjusted"] == e["raw"] == [[0.125, 0.25][i]] * 1000
        assert e["marginal"]["bounds"] == [[-1, 1]] * 999 + [[-1, i + 1]]
    return runs
