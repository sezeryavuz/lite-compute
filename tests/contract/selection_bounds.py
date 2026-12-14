"""Decimal filters must agree across preparation, preview, analysis and replay."""

# SPDX-License-Identifier: Apache-2.0
from decimal import Decimal

from ancestry import rows
from client import lab
from domain import col
from quantities import num, op, ref

boundary = "9007199254740993"
reviewed = "9007199254740994"
# The centre value is exactly one below the first bound and two below
# the other. All these stored values have exact binary64 representations.
values = ["0", "9007199254740992", "9007199254740994"]


def measure(c, numbers=values, kind="float64", scale=0):
    x = col("x", kind, unit="m")
    if kind == "decimal":
        x["scale"] = scale
    schema = dict(format="csv", columns=[x, col("y", "int64", unit="s")])
    if kind == "float64":
        schema["floatReview"] = True
    data = "x,y\n" + "".join(f"{n},{i}\n" for i, n in enumerate(numbers, 1))
    return c.upload(c.dataset("Thresholds"), data.encode(), schema)


def rule(value, op="lt"):
    return dict(column="x", op=op, unit="m", value=value)


def recipe(*where):
    return dict(method="norm@1.0.0", x="y", floatReview=True, where=list(where))


def prepared(c, v, lim):
    test = op("lt", ref("x"), num(lim, "m"))
    version = c.transform(v, [dict(op="filter", expr=test)])
    return [int(x["values"][1]) for x in rows(c, version)["items"]]


def exact(c, v, lim, numbers):
    kept = [i for i, x in enumerate(numbers, 1) if Decimal(x) < Decimal(lim)]
    assert kept == [1, 2] and prepared(c, v, lim) == kept
    r = recipe(rule(lim))
    url = "/versions/" + v["id"]
    preview = c.post(url + "/preview", r)
    expect = dict(total=len(numbers), selected=2, used=2)
    assert preview["population"]["counts"] == expect
    run = c.fit(v, r)
    assert run["result"]["counts"] == expect
    assert run["result"]["exclusions"]["outside"] == list(range(3, len(numbers) + 1))
    # Only y=1 and y=2 enter the Euclidean length.
    assert abs(run["result"]["estimates"]["value"] - 5**0.5) < 1e-12
    replay = c.replay(v, c.export(run))
    assert replay["result"]["hashes"] == run["result"]["hashes"]


def refuse(c, v, r):
    url = "/versions/" + v["id"]
    for path in ("/preview", "/jobs"):
        err = c.post(url + path, r, match='"no-preview"', expected=422)["error"]
        assert err["code"] == "FILTER_PRECISION" and err["column"] == "x"
        assert "binary64" in err["message"] and "threshold" in err["message"]


def check(c):
    for kind in ("int64", "decimal"):
        numbers = [*values[:2], boundary, values[-1]]
        exact(c, measure(c, numbers, kind, 2), boundary, numbers)
    v = measure(c)
    exact(c, v, reviewed, values)
    exact(c, v, "+900719925474099400e-2", values)
    assert prepared(c, v, boundary) == [1, 2]
    for operator in ["eq", "ne", "lt", "le", "gt", "ge"]:
        refuse(c, v, recipe(rule(boundary, operator)))
    for pair in [["0", boundary], [boundary, reviewed], [reviewed, "9007199254740993.9"]]:
        refuse(c, v, recipe(dict(column="x", unit="m", op="between", bounds=pair)))
    # Separate the filter field from the analysed measurement. The same
    # restriction applies to a profile that needs no numerical projection.
    refuse(c, v, dict(method="profile@1.0.1", columns=["y"], where=[rule(boundary)]))
    refuse(c, v, recipe(*([rule("0", "ge")] * 31), rule(boundary)))
    for center, lim in [("0.1", "0.10000000000000001"), ("1", "1.00000000000000001")]:
        numbers = ["0", center, "2"]
        v = measure(c, numbers)
        assert prepared(c, v, lim) == [1, 2]
        refuse(c, v, recipe(rule(lim)))
        exact(c, v, "2.0000", numbers)
    print("Exact and reviewed thresholds agree with preparation and replay. Rounded thresholds blocked.")


if __name__ == "__main__":
    with lab() as c:
        check(c)
