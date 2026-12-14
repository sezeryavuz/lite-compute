"""Check log probabilities without taking logs of rounded output."""

# SPDX-License-Identifier: Apache-2.0
import math

from client import lab
from comparisons import rows
from domain import col, fit, independent, preview_error, references, source

# Freeze the decision and every reference before comparing with worker output.
LOG_ERROR = 1e-6


def run(c):
    failures = []
    checked = []
    spec = dict(response="y", group="g", design=independent, contrast=["A", "B"])

    def retired(v, key, args):
        old = dict(args, method=key + "@1.0.0", floatReview=True)
        failure = c.post("/versions/" + v["id"] + "/preview", old, expected=422)
        assert failure["error"]["code"] == "METHOD"

    def probability(key, result):
        p = result["p"]
        logp = result.get("logP")
        expected = references[key][1]
        checked.append(key)
        if (
            p == 0
            or logp is None
            or not math.isfinite(logp)
            or abs(logp - expected) > LOG_ERROR
            or (p is not None and (not 0 < p <= 1 or abs(math.log(p) - expected) > LOG_ERROR))
        ):
            failures.append((key, p, logp, expected))

    for n in (300, 980, 1200, 800):
        tied = n == 800
        v = rows(c, [("A" if i < n else "B", i // n if tied else i) for i in range(2 * n)])
        if n == 300:
            retired(v, "mann_whitney", spec)
        result = fit(c, v, "mann_whitney", **spec)
        assert result["ties"] == (2 * n - 2 if tied else 0)
        assert result["statistic"] == result["estimate"] == 0
        assert result["calculation"] == "asymptotic" and not result["continuityCorrection"]
        probability("rankUTied" if tied else f"rankU{n}", result)

    paired = dict(spec, design=dict(independent, kind="paired", visit="g"), precision=0, symmetry=True)
    for n in (500, 1950, 2048, 2000):
        tied = n == 2000
        shifts = [0, 0] + [1, 2] * 1000 if tied else list(range(1, n + 1))
        v = source(
            c,
            [(i, "A", value) for i, value in enumerate(shifts)]
            + [(i, "B", 0) for i in reversed(range(len(shifts)))],
            [col("id", "id"), col("g", "text"), col("y", "int64", unit="1")],
        )
        if n == 500:
            retired(v, "signed_rank", paired)
        result = fit(c, v, "signed_rank", **paired)
        assert result["zeros"] == (2 if tied else 0) and result["ties"] == (n - 2 if tied else 0)
        assert result["estimate"] == 1 and result["statistic"] == 0
        assert result["calculation"] == "asymptotic" and not result["continuityCorrection"]
        probability("rankSignedTied" if tied else f"rankSigned{n}", result)

    exact = dict(spec, event="1", fixedMargins=True)

    def table(a, b, x, d):
        return rows(c, [("A", 1)] * a + [("A", 0)] * b + [("B", 1)] * x + [("B", 0)] * d)

    for name, counts in [
        *((f"fixed{n}", (0, n, n, 0)) for n in (250, 525, 600, 50000)),
        ("fixedInterior", (1, 599, 599, 1)),
        ("fixedUnequal", (3, 930, 589, 11)),
        ("fixed600", (600, 0, 0, 600)),
    ]:
        v = table(*counts)
        if name == "fixed250":
            retired(v, "fisher", exact)
        result = fit(c, v, "fisher", **exact)
        assert result["ordering"] == "probability" and result["boundary"] == (0 in counts)
        if not counts[0]:
            assert result["estimate"] == result["interval"][0] == 0
        elif not counts[1]:
            assert result["estimate"] == result["interval"][1] == "infinite"
        else:
            assert 0 < result["interval"][0] < result["estimate"] < result["interval"][1]
        probability(name, result)
    preview_error(c, table(0, 50000, 50001, 0), "fisher", "FISHER_LIMIT", **exact)
    assert len(checked) == 15
    assert not failures, failures
    print("Fifteen tiny rank and Fisher tails, reversed margins and the 100,000 row boundary passed")


if __name__ == "__main__":
    with lab() as c:
        run(c)
