"""Inspect and re-evaluate a historical Kruskal–Wallis study in a temporary library."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

from client import Client, service
from domain import independent, source
from rank_balance import cases, measurements, schema
from review_record import review_record, review_screen

previous = "kruskal@1.0.0"
replacement = "kruskal@1.0.1"


def study(root, old, key):
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        v = source(c, measurements(cases[key]), schema)
        spec = dict(method=previous, response="x", group="group", design=independent, floatReview=True)
        saved = c.fit(v, spec)
        return v, saved, c.export(saved)


def inspect(root, old, new, key):
    v, saved, archive = study(root, old, key)
    ref = float(Fraction(cases[key]["statistic"]))
    assert abs(saved["result"]["estimates"]["statistic"] - ref) > 1e-12 + 1e-10 * ref
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        updated = review_record(c, v, saved, archive, replacement)
        estimates = updated["result"]["estimates"]
        assert estimates["statistic"] == ref
        assert abs(estimates["p"] - math.exp(-ref / 2)) <= 1e-12
        assert ("TIED_RANK_APPROXIMATION" in updated["result"]["warnings"]) == (key == "lone")
        assert updated["recipe"] == dict(saved["recipe"], method=replacement)
        before = saved["environment"]["implementations"]
        after = updated["environment"]["implementations"]
        assert before["analysis"] != after["analysis"]
        assert before["parser"] == after["parser"]


def screen(root, old, new):
    study(root, old, "adjacent")
    review_screen(
        root,
        new,
        previous,
        replacement,
        "Nearly balanced rank sums",
        "Pooled midranks",
        cells=("4.850441e-12",),
    )


if __name__ == "__main__":
    earlier, current = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert earlier != current
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-rank-review-") as tmp:
        for key in ("adjacent", "lone"):
            inspect(Path(tmp) / key, earlier, current, key)
            print(key, "archived result and export preserved, replacement replayed exactly", flush=True)
        screen(Path(tmp) / "browser", earlier, current)
        print("Historical rank warning, explicit review and nonzero H at 320 CSS pixels")
