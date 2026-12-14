"""Units on raw readings, differences and rate-of-change estimates."""

# SPDX-License-Identifier: Apache-2.0
import copy

from client import lab
from domain import col, fit, independent, source
from motion import raw, recipe, schema


def labels(x, y):
    spec = copy.deepcopy(schema)
    spec["columns"][0]["unit"] = x
    spec["columns"][1]["unit"] = y
    return spec


def exact(c):
    for x, y, expected in (
        ("m/s", "kg", "kg/(m/s)"),
        ("kg*m", "mg/L", "mg/L/(kg*m)"),
        ("s", "K", "deltaK/s"),
        ("K", "mm", "mm/deltaK"),
        ("K", "K", "1"),
    ):
        spec = labels(x, y)
        v = c.upload(c.dataset("Reviewed scale"), raw, spec)
        by = copy.deepcopy(recipe)
        by["where"][0]["unit"] = x
        r = c.fit(v, by)
        e = r["result"]["estimates"]
        assert e["slope"]["value"] == "2/1" and e["slope"]["unit"] == expected, (x, y, e["slope"])
        assert e["intercept"]["unit"] == y
        assert c.replay(v, c.export(r))["result"]["estimates"] == e
        if y == "K":
            assert "sum" not in e
            failure = c.post(
                "/versions/" + v["id"] + "/preview",
                dict(method="summary@1.0.0", y="c2", missing="available_cases"),
                expected=422,
            )
            assert failure["error"]["code"] == "ABSOLUTE_TEMPERATURE"
    assert not c.get("/methods/summary@1.0.0?version=" + v["id"])["available"]
    circular = dict(by, y="c1")
    failure = c.post("/versions/" + v["id"] + "/preview", circular, expected=422)
    assert failure["error"]["code"] == "RECIPE"
    for u in ("mixed", "K/s", "m//s"):
        c.upload(c.dataset("Requires conversion"), raw, labels("s", u), bad="EXACT_SCHEMA")


def typed(c):
    for symbol in ("1*°C", "(K)", "K^2", "mixed/s", "(mixed)"):
        spec = dict(format="csv", columns=[col("x", "decimal", unit=symbol)])
        c.upload(c.dataset("Ambiguous units"), b"x\n1\n", spec, bad="UNIT")
    data = [(i, i, 40 + i + (1 if i % 2 else -1)) for i in range(6)]
    cols = [col("id", "id"), col("elapsed", "int64", unit="s"), col("temperature", "int64", unit="°C")]
    v = source(c, data, cols)
    request = dict(response="temperature", design=independent)
    difference = fit(c, v, "one", null="40", nullUnit="°C", **request)
    assert difference["estimate"] == 2.5 and difference["unit"] == "deltaC"
    e = fit(c, v, "linear", predictors=["elapsed"], **request)
    assert [term["unit"] for term in e["coefficients"]] == ["°C", "deltaC/s"]
    out = fit(c, v, "covariance", columns=["temperature", "elapsed"])
    assert out["pairs"][0]["unit"] == "deltaC*s"
    evaluated = fit(c, v, "moments", response="temperature")
    assert evaluated["groups"]["all"]["sum"] is None and evaluated["varianceUnit"] == "deltaC^2"


if __name__ == "__main__":
    with lab() as client:
        exact(client)
        typed(client)
    print("Exact rates, unit grouping, affine response contrasts and replay passed")
