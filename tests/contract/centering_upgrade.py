"""Compare nine previously accepted receipts with explicit replacement jobs."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path

from centres import CONTRAST, FIELDS, GROUPS, RESPONSE, M, split, split_check
from client import Client, service
from comparisons import rows
from domain import col, independent, method_id, references, source
from nearly_affine import REQUEST, series, verify
from review_record import review_record, review_screen

PREVIOUS = {
    "one": 1,
    "welch": 1,
    "student": 1,
    "paired": 0,
    "yuen": 1,
    "covariance": 1,
    "pearson": 2,
    "anova": 2,
    "welch_anova": 2,
}


def earlier(c, v, key, args):
    return c.fit(v, dict(args, method=key + "@1.0." + str(PREVIOUS[key]), floatReview=True))


def cancelling(c):
    return rows(c, [("B", x) for x in (M, 1, -M)] + [("A", x) for x in (-1, 0, 1)])


def keep(c):
    cases = {}

    def take(v, key, req):
        run = earlier(c, v, key, req)
        cases[key] = (v, run, c.export(run))

    v = cancelling(c)
    take(v, "one", dict(RESPONSE, where=[dict(column="g", op="eq", value="B")], null="0", nullUnit="1"))
    for key in ("student", "welch"):
        take(v, key, dict(CONTRAST, commonVariance=key == "student"))
    take(v, "welch_anova", dict(GROUPS, commonVariance=False))
    take(split(c, 26), "anova", dict(GROUPS, commonVariance=True))
    pair = source(
        c, [(i, g, x if g == "B" else 0) for i, x in enumerate((M, 1, -M)) for g in "AB"], FIELDS
    )
    take(pair, "paired", dict(CONTRAST, design=dict(independent, kind="paired", visit="g")))
    a = [-5, -4, -3, -2, -1, 1, 2, 3, 4, 5]
    b = [-8 * M, -4 * M, -M, 0, 0, 0, 1, M, 4 * M, 8 * M]
    take(rows(c, [("A", x) for x in a] + [("B", x) for x in b]), "yuen", CONTRAST)
    v = source(c, [(M, 1), (1, 1), (M, -1), (-1, -1)], [col(i, "int64", unit="1") for i in ("x", "y")])
    take(v, "covariance", dict(columns=["x", "y"]))
    take(series(c, 20, 1), "pearson", REQUEST)
    assert cases.keys() == PREVIOUS.keys()
    return cases


def results(key, before, after):
    if key == "anova":
        f = references["split26"][1]
        assert abs(before["statistic"] / f - 1) > 1e-3
        split_check(after, key, 26)
    elif key == "pearson":
        assert abs(before["pairs"][0]["logP"] - references["near20"][2]) > 1e-6
        verify(after["pairs"][0], 20, 1)
    else:

        def scalar(e):
            if key == "welch_anova":
                return e["groups"]["B"]["mean"]
            if key == "covariance":
                return e["pairs"][0]["estimate"]
            return e["estimate"]

        assert scalar(before) == 0
        assert scalar(after) == {"yuen": 1 / 6, "covariance": 2 / 3}.get(key, 1 / 3)


def check(old, new, root):
    with service(root, executable=old) as (host, code, _):
        cases = keep(Client(host, code))
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        for key, (v, r, bundle) in cases.items():
            updated = review_record(c, v, r, bundle, method_id(key))
            results(key, r["result"]["estimates"], updated["result"]["estimates"])
            print(
                key,
                "old export preserved, prior calculation blocked, reviewed estimate verified",
                flush=True,
            )


if __name__ == "__main__":
    old, new = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-centering-") as tmp:
        check(old, new, Path(tmp) / "receipts")
        ui = Path(tmp) / "browser"
        with service(ui, executable=old) as (host, code, _):
            c = Client(host, code)
            earlier(c, cancelling(c), "welch", dict(CONTRAST, commonVariance=False))
        review_screen(ui, new, "welch@1.0.1", method_id("welch"), "large values cancel", "0.3333333 1")
        print("Welch correction confirmed by keyboard, both records retained")
