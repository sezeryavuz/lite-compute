# SPDX-License-Identifier: Apache-2.0
"""Check the exact shared population and every coordinate behind a pair plot."""

from client import lab
from domain import close, col, method_id, preview_error, references, source


def matrix(c):
    columns = [
        col(k, "int64", unit=u, nulls=["NA"]) for k, u in zip("xyz", ("m", "s", "mV"), strict=True)
    ]
    rows = [(i % 9, (52 - i) % 7, i * (1 + i % 2)) for i in range(1, 52)]
    data = [list(row) for row in rows]
    for j in range(3):
        data[4 + j][j] = "NA"
    return source(c, data, columns), rows


def run(c):
    v, rows = matrix(c)
    for method in ("covariance", "pearson", "spearman"):
        preview_error(c, v, method, "MISSING_REQUIRED", columns=list("xyz"))
        recipe = dict(
            method=method_id(method), floatReview=True, columns=list("xyz"), missing="complete_cases"
        )
        result = c.fit(v, recipe)
        r = result["result"]
        assert r["counts"] == dict(total=51, selected=51, used=48)
        assert r["exclusions"]["missing"] == [5, 6, 7]
        e = r["estimates"]
        assert e["variables"] == list("xyz") and e["axisUnits"] == dict(x="m", y="s", z="mV")
        assert [p["left"] + p["right"] for p in e["pairs"]] == ["xy", "xz", "yz"]
        assert all(p["n"] == 48 and "p" not in p for p in e["pairs"])
        close([p["estimate"] for p in e["pairs"]], references["matrix" + method])
        section = "/runs/" + result["id"] + "/diagnostics"
        detail = []
        for offset in range(0, 48, 8):
            detail.extend(c.get(section + "?offset=" + str(offset) + "&limit=8")["items"])
        assert detail[:40] == r["diagnostics"]
        assert [p["record"] for p in detail] == [i for i in range(1, 52) if i not in (5, 6, 7)]
        if method == "spearman":
            assert [q for p in detail for q in p["coordinates"]] == references["matrixRanks"]
            assert all(pair["rank"] == "average" for pair in e["pairs"])
            for j, (l, h) in enumerate([(0, 1), (0, 2), (1, 2)]):
                pair = e["pairs"][j]
                reverse = references["matrixspearman"][j] < 0
                assert pair["orderComparison"] == ("reversed" if reverse else "same")
                ranks = references["matrixRanks"]
                left = ranks[l::3]
                right = [49 - q if reverse else q for q in ranks[h::3]]
                assert pair["differentRanks"] == sum(a != b for a, b in zip(left, right, strict=True))
                assert "roundedToBoundary" not in pair
        else:
            for point in detail:
                assert point["coordinates"] == list(rows[point["record"] - 1])
        assert c.replay(v, c.export(result))["result"]["hashes"] == r["hashes"]
    x = [f"x{i}" for i in range(17)]
    wide = source(
        c, [[i + j for i in range(17)] for j in range(4)], [col(key, "int64", unit="1") for key in x]
    )
    preview_error(c, wide, "covariance", "WIDTH", columns=x)
    allowed = c.fit(wide, dict(method=method_id("covariance"), floatReview=True, columns=x[:-1]))[
        "result"
    ]
    assert len(allowed["estimates"]["pairs"]) == 120
    assert all(len(v["coordinates"]) == 16 for v in allowed["diagnostics"])
    print(
        "One common mask, 9 estimates, 144 tied ranks, all paged coordinates, replay and 16-column limit passed"
    )


if __name__ == "__main__":
    with lab() as c:
        run(c)
