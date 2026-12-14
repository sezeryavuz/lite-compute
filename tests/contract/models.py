# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

from client import lab
from domain import (
    close,
    col,
    fit,
    independent,
    nist_rights,
    refdata,
    references,
    source,
    strd,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "science"))
import factorial_diagnostics
import factorial_tails
from independent import factorial

schema = dict(
    format="csv",
    columns=[
        col("sample", "id"),
        col("x", "int64", unit="1"),
        col("z", "int64", unit="1"),
        col("y", "int64", unit="mV"),
    ],
)
recipe = dict(
    method="linear@1.0.4",
    response="y",
    predictors=["x", "z"],
    floatReview=True,
    design=dict(kind="independent", unitKey="sample", independent=True, allocation="specimen"),
)


def factorial_study(c):
    d = c.dataset("Factorial")
    parent = ""
    before = original = None
    for delta, scale in [(0, 1), (8, 1), (0, 1000)]:
        b = "".join(factorial(delta=delta, scale=scale)).encode()
        if not delta and scale == 1:
            assert (
                hashlib.sha256(b).hexdigest()
                == "84f62681ec79d040beb414578fcc10311ead966ba3994a5d1d8985b7fc053162"
            )
        s = json.loads(json.dumps(schema))
        if scale == 1000:
            s["columns"][-1]["unit"] = "µV"
        begin = time.monotonic()
        v = c.upload(d, b, s, parent)
        print("freeze", time.monotonic() - begin, flush=True)
        begin = time.monotonic()
        r = c.fit(v, recipe)
        print("fit", time.monotonic() - begin, flush=True)
        result = r["result"]
        assert result["counts"] == dict(total=120000, selected=120000, used=120000)
        e = result["estimates"]
        coef = [x["estimate"] for x in e["coefficients"]]
        se = [x["se"] for x in e["coefficients"]]
        print("C", delta, scale, coef, se, e["r2"], flush=True)
        close(coef, [(b + delta / 120000) * scale for b in (10, 2, -3)])
        close([v / scale for v in coef + se] + [e["r2"]], references["factorial" + str(delta)])
        assert e["residualDf"] == 119997
        assert len(c.get("/runs/" + r["id"] + "/diagnostics?offset=119999")["items"]) == 1
        if delta:
            assert before and original
            assert (
                original["raw"]["sha256"] != v["raw"]["sha256"]
                and original["table"]["typed"] != v["table"]["typed"]
            )
            for k in ("used", "selected", "method", "recipe"):
                assert before["result"]["hashes"][k] == result["hashes"][k]
            diff = c.get("/runs/" + before["id"] + "/compare?with=" + r["id"])
            assert diff["first"] == "raw"
            change = diff["rowChanges"]
            assert change["key"] == "sample" and change["edits"][0]["record"] == 120000
            assert change["edits"][0]["column"] == "y"
        else:
            close(e["sse"], 120000 * scale**2)
            close(e["tss"], 1680000 * scale**2)
            close(e["rmse"], scale)
            close(e["r2"], 13 / 14)
            close(se, [scale / math.sqrt(119997)] * 3)
        if not delta and scale == 1:
            before = r
            original = v
            parent = v["id"]
            files = c.export(r)
            factorial_tails.compare_fit(e)
            factorial_diagnostics.check(e, files[0]["diagnostics.jsonl"])
            for retired in (
                "linear@1.0.0",
                "linear@1.0.1",
                "linear@1.0.2",
                "hc3@1.0.0",
                "hc3@1.0.1",
                "hc3@1.0.2",
                "linear@1.0.3",
                "hc3@1.0.3",
            ):
                c.post("/versions/" + v["id"] + "/preview", dict(recipe, method=retired), expected=422)
            with lab() as second:
                begin = time.monotonic()
                w = second.upload(second.dataset("Replay"), files[0]["source-01.csv"], s)
                second.replay(w, files)
                print("full C replay", time.monotonic() - begin, flush=True)


def nist(c):
    for name in ("Norris", "Longley"):
        info = strd[name]
        rows = refdata(name)
        predictors = ["x%d" % i for i in range(1, len(rows[0]))]
        cols = [col("id", "id")] + [col(i, "decimal", unit="1", scale=6) for i in ["y", *predictors]]
        v = source(c, [(i, *row) for i, row in enumerate(rows)], cols, name, nist_rights(name))
        result = c.fit(v, dict(recipe, predictors=predictors, design=independent))["result"]
        est = result["estimates"]
        for i, term in enumerate(est["coefficients"]):
            ref = info["coef"][i]
            close(
                term["estimate"], ref, info["coefRel"] * max(1, abs(ref)) if "coefRel" in info else None
            )
            close(term["se"], info["se"][i])
        close(est["r2"], info["r2"])
        if name == "Longley":
            assert "RAW_SCALING" in result["warnings"]
        print(name, "passed", est["rawCondition"], est["scaledCondition"], flush=True)
    values = refdata("AtmWtAg")
    v = source(
        c,
        [(i, *r) for i, r in enumerate(values)],
        [col("id", "id"), col("g", "text"), col("y", "decimal", unit="1", scale=8)],
        "AtmWtAg",
        nist_rights("AtmWtAg"),
    )
    options = dict(group="g", response="y", design=independent, commonVariance=True)
    f = fit(c, v, "anova", **options)
    t = fit(c, v, "student", **options, contrast=["1", "2"])
    close(f["statistic"], strd["AtmWtAg"]["f"], 1e-6)
    close(f["statistic"], t["statistic"] ** 2, 1e-6)
    print("AtmWtAg F", f["statistic"], "pooled t²", t["statistic"] ** 2, flush=True)


def small(c):
    values = [(i, i, y) for i, y in enumerate([5, 4, 4, 6, 8, 9], 1)]
    v = source(c, values, [col("id", "id"), col("x", "int64", unit="1"), col("y", "int64", unit="1")])
    e = fit(c, v, "hc3", predictors=["x"], response="y", design=independent)
    close([t["se"] for t in e["coefficients"]], references["hc3"])
    for i, k in enumerate(("covariance", "pearson", "spearman")):
        opts = dict(columns=["x", "y"])
        if k == "pearson":
            opts.update(inference=True, design=dict(independent, bivariateNormal=True))
        pair = fit(c, v, k, **opts)["pairs"][0]
        close(pair["estimate"], references["association"][i])
        if k == "pearson":
            close(pair["interval"], references["association"][3:])
    print("C3 and HC3 passed", flush=True)


if __name__ == "__main__":
    with lab() as c:
        if len(sys.argv) == 2 or "factorial" in sys.argv:
            factorial_study(c)
        if len(sys.argv) == 2 or "small" in sys.argv:
            small(c)
        if os.getenv("LC_STRD"):
            nist(c)
