"""Audit all five historical near-underflow failures without reusing them."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
import tempfile
from pathlib import Path

from client import Client, service
from comparisons import rows
from domain import close, col, independent, references, source
from review_record import review_record, review_screen

PAIRS = dict(
    method="pearson@1.0.1",
    columns=["x", "y"],
    inference=True,
    design=dict(independent, bivariateNormal=True),
    floatReview=True,
)
MODEL = dict(response="y", predictors=["x"], design=independent, floatReview=True)


def paired_vectors(c, slope):
    corners = [(x, e) for x in (-1, 1) for e in (-1000, 1000)] * 256
    return source(
        c,
        [(i, x, slope * x + e) for i, (x, e) in enumerate(corners)],
        [col("id", "id"), col("x", "int64", unit="1"), col("y", "int64", unit="1")],
    )


def observe(result, key):
    if key in ("Slope", "HC3"):
        return result["coefficients"][1]
    if key == "Correlation":
        return result["pairs"][0]
    return result


def original(c):
    v = paired_vectors(c, 1793)
    runs = []

    def keep(v, key, recipe, replacement):
        r = c.fit(v, recipe)
        test = observe(r["result"]["estimates"], key)
        assert 0 < test["p"] < sys.float_info.min
        assert abs(test["logP"] - references["edge" + key][2]) > 1e-6
        runs.append((v, r, c.export(r), replacement, key))

    keep(v, "Correlation", PAIRS, "pearson@1.0.4")
    keep(v, "Slope", dict(MODEL, method="linear@1.0.2"), "linear@1.0.4")
    keep(paired_vectors(c, 1200), "HC3", dict(MODEL, method="hc3@1.0.2"), "hc3@1.0.4")
    for name, shift, ref in [("anova", 1560, "F"), ("welch_anova", 1802, "WelchF")]:
        v = rows(c, [(str(g), g * shift + e) for g in (-1, 0, 1) for e in [-1000, 1000] * 256])
        recipe = dict(
            method=name + "@1.0.1",
            design=independent,
            commonVariance=name == "anova",
            group="g",
            response="y",
            floatReview=True,
        )
        keep(v, ref, recipe, name + "@1.0.3")
    return runs


def inspect(root, old, new):
    with service(root, executable=old) as (host, code, _):
        saved = original(Client(host, code))
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        for v, run, package, method, key in saved:
            updated = review_record(c, v, run, package, method)
            changes = {
                k for k, h in run["result"]["hashes"].items() if updated["result"]["hashes"][k] != h
            }
            assert changes - {"summary"} == {"recipe", "method", "core", "estimates"}, changes
            test = observe(updated["result"]["estimates"], key)
            prior = observe(run["result"]["estimates"], key)["statistic"]
            # The new Pearson and F implementations compute centred
            # products before rounding. Compare each build with R.
            reference = references["edge" + key][0]
            close(prior, reference)
            close(test["statistic"], reference)
            if key in ("Slope", "HC3"):
                assert test["statistic"] == prior
            if key == "Correlation":
                assert test["statistic"] == 1.793 * math.sqrt(1022)
            print(key, prior, test["statistic"], reference, flush=True)
            assert test["p"] is None and test["tail"] == "Below normal binary64 range"
            assert abs(test["logP"] - references["edge" + key][2]) <= 1e-6
            print(
                key,
                "earlier export preserved, historical contract denied and new log tail reproduced",
                flush=True,
            )


if __name__ == "__main__":
    old, new = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-log-") as tmp:
        inspect(Path(tmp) / "study", old, new)
        ui = Path(tmp) / "browser"
        with service(ui, executable=old) as (host, code, _):
            c = Client(host, code)
            c.fit(paired_vectors(c, 1793), PAIRS)
        review_screen(
            ui, new, PAIRS["method"], "pearson@1.0.4", "logarithm can lose precision", "log p = -738.6873"
        )
        print("Old association opened, reviewed and recalculated through the keyboard")
