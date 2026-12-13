# SPDX-License-Identifier: Apache-2.0
"""Independent point counts across whole computation graphs and both input arms."""

import tempfile
from pathlib import Path

from ancestry import rows
from client import Client, lab, service
from domain import col, source

number = col("x", "int64", unit="mm")
order = dict(op="sort", keys=["x"])
join = dict(op="join", keys={"id": "id"}, how="left", cardinality="1:1", prefix="r_")


def preview(c, v, steps, right=""):
    return c.post("/versions/" + v["id"] + "/transforms/preview", dict(steps=steps, right=right))[
        "estimate"
    ]


def limits(c):
    v = source(c, [("001", 12), ("002", 10)], [col("id", "id"), number])
    copies = [dict(op="derive", id=f"x{i}", name=f"x{i}", expr=dict(column="x")) for i in range(17)]
    w = c.transform(v, copies[:16])
    c.transform(w, copies[16:], error="STEP_LIMIT")
    b = preview(c, w, [order] * 16)
    assert (b["upstream"], b["evaluations"], b["steps"], b["rowsWritten"]) == (32, 64, 32, 32)
    assert (b["joins"], b["derived"], b["peakColumns"], b["peakRows"]) == (0, 16, 18, 2)
    assert b["scratchBytes"] == 512 * 2**20 and b["savedBytes"] >= 4 * 2**20
    c.transform(w, [order] * 17, error="STEP_LIMIT")
    c.transform(v, [join], error="JOIN_INPUT")
    c.transform(v, [dict(op="notSupported")], error="TRANSFORM")
    c.transform(v, [dict(op="project", columns="x")], error="RECIPE")
    c.transform(v, [order], right=w["id"], error="JOIN_INPUT")
    c.transform(v, [dict(join, cardinality="m:m")], right=w["id"], error="JOIN_TYPE")
    # The two branches share a derived ancestor with two rows.
    seed = c.transform(v, [order])
    a = c.transform(seed, [order])
    z = c.transform(seed, [dict(order, descending=True)])
    b = preview(c, a, [join], z["id"])
    # Three distinct two-row sorts plus 2*3 joined columns.
    assert b["steps"] == 4 and b["upstream"] == 6 and b["evaluations"] == 12
    first = c.transform(a, [join], right=z["id"])
    second = c.transform(first, [dict(join, prefix="s_")], right=v["id"])
    assert second["table"]["sample"][0] == ["002", "10", "10", "10"]
    b = preview(c, second, [order])
    assert (b["steps"], b["joins"], b["evaluations"]) == (6, 2, 22)
    c.transform(second, [dict(join, prefix="t_")], right=seed["id"], error="STEP_LIMIT")
    r = c.fit(second, dict(method="moments@1.0.0", floatReview=True, response="x"))
    assert c.replay(second, c.export(r))["result"]["estimates"] == r["result"]["estimates"]


def pivots(c):
    fields = ["x" + str(i) for i in range(129)]
    v = source(
        c,
        [("001", k, i) for i, k in enumerate(fields[:128])],
        [col("id", "id"), col("label", "text"), number],
    )
    step = dict(op="wide", keys=["id"], variable="label", value="x", levels=fields[:128])
    w = c.transform(v, [step])
    assert w["table"]["rows"] == 1
    assert w["table"]["sample"][0] == ["001", *map(str, range(128))]
    assert w["table"]["quality"]["evaluations"] == 128 * 128
    c.transform(v, [dict(step, levels=fields)], error="PIVOT_LIMIT")


def sparse(c):
    step = dict(op="wide", keys=["id"], variable="label", value="x")
    v = source(
        c,
        [
            ("03", "c", "0.06"),
            ("01", "a", "NA"),
            ("03", "a", "0.02"),
            ("01", "b", "0.04"),
            ("05", "b", "0.05"),
        ],
        [
            col("id", "id"),
            col("label", "text"),
            col(
                "x", "decimal", scale=2, unit="mm", nulls=["NA"], nullReasons={"NA": "failed_measurement"}
            ),
        ],
    )
    w = c.transform(v, [dict(step, levels=["b", "a", "c"])])
    records = rows(c, w)["items"]
    assert [r["values"] for r in records] == [
        ["03", None, "0.02", "0.06"],
        ["01", "0.04", None, None],
        ["05", "0.05", None, None],
    ]
    assert [r["left"] for r in records] == [[1, 3], [2, 4], [5]]

    def absent(k):
        return dict(column=k, kind="absent", reason="structural")

    assert [r["missing"] for r in records] == [
        [absent(2)],
        [dict(column=3, kind="sentinel", reason="failed_measurement"), absent(4)],
        [absent(3), absent(4)],
    ]
    for labels in (["a", "b"], ["a", "b", "c", "d"]):
        c.transform(v, [dict(step, levels=labels)], error="PIVOT_LEVELS")


if __name__ == "__main__":
    with lab() as c:
        limits(c)
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-pivots-") as tmp:
        with service(Path(tmp) / "library", profile="laptop") as (host, code, _):
            c = Client(host, code)
            pivots(c)
            sparse(c)
    print(
        "32 steps, 16 derived columns, two joins, shared ancestors, replay and 128 pivot outputs passed"
    )
