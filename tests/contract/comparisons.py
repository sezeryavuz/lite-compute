# SPDX-License-Identifier: Apache-2.0
from client import lab
from domain import close, fit, independent, preview_error, references, source
from formats import assay_schema, col
from transform import assay, clean

welch = dict(
    method="welch@1.0.0",
    response="level",
    group="arm",
    contrast=["B", "A"],
    where=[dict(column="role", op="eq", value="specimen")],
    design=dict(kind="independent", unitKey="sample", allocation="specimen", independent=True),
    missing="complete_cases",
    alternative="two-sided",
    confidence="0.95",
    floatReview=True,
)


def study(c):
    v = c.upload(c.dataset("Assay"), assay, assay_schema())
    w = c.transform(v, clean)
    req = {k: v for k, v in welch.items() if k not in ("method", "floatReview")}
    preview_error(c, w, "welch", "MISSING_REQUIRED", **dict(req, missing="stop"))
    for flag in ("weight", "cluster", "replicate", "dependent", "block"):
        preview_error(c, w, "welch", "DESIGN", **dict(req, design={**req["design"], flag: "sample"}))
    preview_error(c, w, "welch", "CENSORED", **dict(req, design={**req["design"], "censoring": "left"}))
    preview_error(c, w, "student", "VARIANCE", **req)
    for k in ("welch", "student"):
        r = c.fit(w, {**welch, "method": k + "@1.0.0", "commonVariance": k == "student"})
        assert r["result"]["counts"] == dict(total=10, selected=9, used=7)
        e = r["result"]["estimates"]
        assert e["direction"] == "B minus A" and e["unit"] == "mg/L" and e["estimate"] == 2
        assert "SMALL_N" in r["result"]["warnings"]
        close([e["statistic"], e["df"], e["se"], e["p"], *e["interval"]], references[k])
        if k == "welch":
            b = c.export(r)
            with lab() as second:
                fresh = second.upload(
                    second.dataset("Independent assay"), b[0]["source-01.csv"], assay_schema()
                )
                version = second.transform(fresh, clean)
                second.replay(version, b)
    sensitivity = fit(
        c, w, "welch", **dict(req, where=req["where"] + [dict(column="sample", op="ne", value="008")])
    )
    close(sensitivity["estimate"], 4 / 3)
    dup = c.upload(v["dataset"], assay.replace(b"008", b"001"), assay_schema())
    preview_error(c, c.transform(dup, clean), "welch", "REPEATED_UNIT", **req)
    print("Welch, Student, sensitivity, negative designs and clean replay passed", flush=True)


def rows(c, values):
    return source(
        c,
        [(i, g, y) for i, (g, y) in enumerate(values)],
        [col("id", "id"), col("g", "text"), col("y", "int64", unit="1")],
    )


def tests(c):
    req = dict(response="y", group="g", design=independent, contrast=["A", "B"])
    x = rows(c, [(g, i) for i, g in enumerate("AAABBB", 1)])
    close(fit(c, x, "mann_whitney", **req)["p"], references["u"][0])
    t = rows(c, [(g, i) for i, g in zip([1, 2, 3, 3, 4, 5], "AAABBB")])
    assert fit(c, t, "mann_whitney", **req)["p"] is None
    p = source(
        c,
        [("1", "B", 1), ("2", "A", 3), ("3", "A", 4), ("1", "A", 2), ("3", "B", 1), ("2", "B", 1)],
        [col("id", "id"), col("g", "text"), col("y", "int64", unit="1")],
    )
    pairs = dict(req, design=dict(independent, kind="paired", visit="g"))
    e = fit(c, p, "paired", **pairs)
    close([e["statistic"], e["df"], e["se"], e["p"], *e["interval"]], references["paired"])
    close(fit(c, p, "signed_rank", **pairs, precision=0, symmetry=True)["p"], references["signed"][0])

    def categorical(counts):
        values = []
        for g, row in zip(["A", "B"], counts):
            for y, n in zip([1, 0], row):
                values.extend([(g, y)] * n)
        return rows(c, values)

    small = categorical([[1, 9], [11, 3]])
    e = fit(c, small, "fisher", **req, event="1", fixedMargins=True)
    close(e["p"], 41 / 14858)
    large = categorical([[11, 22], [33, 14]])
    close(
        fit(c, large, "chi_square", response="y", group="g", design=independent)["statistic"],
        references["chi"][0],
    )
    print("keyed pairs, ranks, Fisher and chi-square passed", flush=True)
    v = rows(
        c,
        [
            (g, y)
            for g, y in zip("AAAAAABBBBBBCCCCCC", [*range(1, 7), *range(4, 10), 10, 11, 12, 13, 14, 16])
        ],
    )
    for k in ("kruskal", "anova", "welch_anova", "tukey", "games_howell"):
        if k in ("tukey", "games_howell"):
            preview_error(
                c,
                v,
                k,
                "REFERENCE_HOLD",
                response="y",
                group="g",
                design=independent,
                commonVariance=k == "tukey",
            )
            print(k, "hold confirmed")
            continue
        e = fit(c, v, k, response="y", group="g", design=independent, commonVariance=k == "anova")
        if k == "kruskal":
            close(e["statistic"], references[k][0])
        else:
            close([e["statistic"], e["df1"], e["df2"], e["p"]], references[k])
        print(k, "passed", flush=True)


if __name__ == "__main__":
    with lab() as c:
        study(c)
        tests(c)
