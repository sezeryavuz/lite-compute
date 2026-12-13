# SPDX-License-Identifier: Apache-2.0
"""Frozen p.adjust references, including out-of-order ties and supplied intervals."""

from client import lab
from domain import close, col, fit, method_id, preview_error, references, source

values = ["0.30", "0.06", "0.06", "0.01", "0.002", "1"]
ids = ["location", "spread", "contrast-2", "contrast-1", "first", "last"]
marginal = dict(lower="low", upper="high", level="0.95")


def table(c, *, bottom=None, unit="m"):
    rows = [(p, i - 3 if i != 4 or bottom is None else bottom, i + 1) for i, p in enumerate(values)]
    return source(
        c,
        rows,
        [
            col("p", "decimal", unit="1", scale=3),
            col("low", "int64", unit="m", nulls=["NA"]),
            col("high", "int64", unit=unit),
        ],
    )


def run(c):
    v = table(c)
    common = dict(columns=["p"], family="Six decisions", hypotheses=ids, inputKind="ordinary")
    for method, key in (("holm", "mixedHolm"), ("bh", "mixedBH")):
        r = dict(common, marginal=marginal)
        if method == "bh":
            r["dependence"] = "positive"
        recipe = dict(r, floatReview=True, method=method_id(method))
        result = c.fit(v, recipe)
        assert result["recipe"] == recipe and "MARGINAL_ONLY" in result["result"]["warnings"]
        e = result["result"]["estimates"]
        assert e["ids"] == ids and e["family"] == common["family"] and e["size"] == 6
        assert e["raw"] == list(map(float, values)) and e["inputKind"] == "ordinary"
        assert e["marginal"] == dict(
            unit="m", level=0.95, source="supplied", bounds=[[i - 3, i + 1] for i in range(6)]
        )
        close(e["adjusted"], references[key])
        assert e["adjusted"][1] == e["adjusted"][2]
        assert c.replay(v, c.export(result))["result"]["estimates"] == e
        files, _ = c.export(result, "receipt")
        assert b"contrast-2" not in b"".join(files.values())
        assert b'"bounds"' not in files["result.json"]
        for inp in ("adjusted", "simultaneous", "unknown", "", None):
            preview_error(c, v, method, "DOUBLE_ADJUSTMENT", **dict(r, inputKind=inp))
        preview_error(c, v, method, "INTERVAL", **dict(r, marginal=dict(marginal, lower="high")))
        preview_error(c, v, method, "INTERVAL", **dict(r, marginal=dict(marginal, lower="p")))
        preview_error(c, v, method, "CONVENTION", **dict(r, marginal=dict(marginal, level="0.9")))
        preview_error(c, v, method, "FAMILY", **dict(r, hypotheses=ids[:5]))
    req = dict(common, marginal=marginal)
    preview_error(c, table(c, unit="s"), "holm", "UNIT", **req)
    for value, code in ((6, "INTERVAL"), ("NA", "MISSING_REQUIRED")):
        invalid = table(c, bottom=value)
        err = c.post(
            "/versions/" + invalid["id"] + "/preview",
            dict(req, method=method_id("holm"), floatReview=True),
            expected=422,
        )["error"]
        assert err["code"] == code and err["records"] == [5], err
    for n in (1000, 1001):
        data = source(c, [("0.1",)] * n, [col("p", "decimal", scale=1, unit="1")])
        recipe = dict(common, hypotheses=["h" + str(i) for i in range(n)])
        if n == 1001:
            preview_error(c, data, "holm", "FAMILY", **recipe)
        else:
            assert fit(c, data, "holm", **recipe)["adjusted"] == [1] * n
            close(fit(c, data, "bh", dependence="independent", **recipe)["adjusted"], [0.1] * n)
    print("R p.adjust, supplied marginal bounds, complete families, 1,000 vs 1,001 and refusals passed")


if __name__ == "__main__":
    with lab() as c:
        run(c)
