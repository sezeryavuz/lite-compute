"""Check raw, expanded and pairwise column limits with full-rank examples."""

# SPDX-License-Identifier: Apache-2.0
import math

from client import lab
from domain import close, col, fit, independent, preview_error, source


def signs(row, column):
    return 1 - 2 * ((row & column).bit_count() % 2)


def verify_width(c):
    # Nonconstant columns of the 64 by 64 Walsh matrix are orthogonal and
    # balanced. Leave column 63 out so the residual is orthogonal to the
    # design even at the width limit. The response has squared norm about
    # its mean of 64 * (2^2 + 3^2 + 1). Every leverage is exactly 1/2.
    keys = [f"x{i}" for i in range(1, 33)]
    rows = []
    for i in range(64):
        cols = [signs(i, j) for j in range(1, 33)]
        rows.append((i, 10 + 2 * cols[0] - 3 * cols[1] + signs(i, 63), *cols))
    schema = [col("id", "id"), col("y", "int64", unit="mV")]
    v = source(c, rows, schema + [col(k, "int64", unit="1") for k in keys])
    options = dict(response="y", design=independent)
    for method in ("linear", "hc3"):
        e = fit(c, v, method, **options, predictors=keys[:31])
        assert e["rank"] == e["residualDf"] == 32
        close([z["estimate"] for z in e["coefficients"]], [10, 2, -3] + [0] * 29)
        close(
            [z["se"] for z in e["coefficients"]], [math.sqrt(1 / 32) if method == "linear" else 0.25] * 32
        )
        close([e["r2"], e["sse"], e["scaledCondition"]], [13 / 14, 64, 1])
        preview_error(c, v, method, "WIDTH", **options, predictors=keys)
        # x1 * x30 = x31. Adding this term makes a nonredundant 33rd
        # column when x32 is already present.
        preview_error(
            c,
            v,
            method,
            "DESIGN_WIDTH",
            **options,
            predictors=keys[:30] + ["x32"],
            interactions=[["x1", "x30"]],
        )
    reduced = fit(c, v, "linear", **options, predictors=keys[:30], interactions=[["x1", "x30"]])
    assert reduced["rank"] == 32
    close([reduced["r2"], reduced["sse"]], [13 / 14, 64])
    associations = fit(c, v, "pearson", columns=keys[:16])
    assert len(associations["pairs"]) == 120
    close([p["estimate"] for p in associations["pairs"]], [0] * 120)
    preview_error(c, v, "pearson", "WIDTH", columns=keys[:17])

    # A factor with 32 levels consumes all 31 non-intercept terms.
    levels = [f"level{i}" for i in range(32)]
    rows = [
        (2 * i + j, 10 + 2 * i + 2 * j - 1, g, 2 * j - 1) for i, g in enumerate(levels) for j in (0, 1)
    ]
    factor = col("g", "category", levels=levels, reference=levels[0])
    v = source(c, rows, schema + [factor, col("x", "int64", unit="1")])
    options.update(references={"g": levels[0]})
    e = fit(c, v, "linear", **options, predictors=["g"])
    assert e["rank"] == 32
    close([b["estimate"] for b in e["coefficients"]], [10] + [2 * k for k in range(1, 32)])
    close(e["sse"], 64)
    preview_error(c, v, "linear", "DESIGN_WIDTH", **options, predictors=["g", "x"])


def verify_vectors(c):
    # 125000 is divisible by eight. Every block of eight balances the
    # first seven columns. The eighth is constant within a block, so its
    # covariance with each of the others is zero even in the last block.
    keys = [f"v{i}" for i in range(1, 9)]
    schema = [col(k, "int64", unit="1") for k in ["ordinal", *keys]]
    patterns = [tuple(signs(i, j) for j in range(1, 9)) for i in range(16)]
    rows = ((i + 1, *patterns[i % 16]) for i in range(150001))
    v = source(c, rows, schema, "Vector boundaries")

    def prefix(n):
        return [dict(column="ordinal", op="le", value=str(n), unit="1")]

    preview_error(c, v, "norm", "VECTOR_LIMIT", x=keys[0])
    preview_error(
        c, v, "norm", "FILTER_UNIT", x=keys[0], where=[dict(column="ordinal", op="le", value="150000")]
    )
    magnitude = fit(c, v, "norm", x=keys[0], where=prefix(150000))
    close(magnitude["value"], math.sqrt(150000))
    preview_error(c, v, "covariance", "VECTOR_LIMIT", columns=keys, where=prefix(125001))
    accepted = fit(c, v, "covariance", columns=keys, where=prefix(125000))
    assert len(accepted["pairs"]) == 28 and all(p["n"] == 125000 for p in accepted["pairs"])
    close([p["estimate"] for p in accepted["pairs"]], [0] * 28)


if __name__ == "__main__":
    with lab() as c:
        verify_width(c)
        verify_vectors(c)
    print("Full-width OLS, HC3, interaction, factor and vector dimensions passed")
