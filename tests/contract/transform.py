# SPDX-License-Identifier: Apache-2.0
from pathlib import Path

from client import lab
from formats import assay_schema, col

assay = (Path(__file__).resolve().parents[2] / "web/examples/assay.csv").read_bytes()
clean = [
    dict(op="recode", column="arm", mapping={"B ": "B"}, levels=["A", "B"], reference="A"),
    dict(op="convert", column="level", to="mg/L", scale=3, unitColumn="unit"),
]


def main():
    with lab() as c:
        d = c.dataset("Assay")
        v = c.upload(d, assay, assay_schema())
        w = c.transform(v, clean)
        assert w["table"]["sample"][4] == ["005", "B", "12.000", "mg/L", "specimen"]
        assert [x["changed"] for x in w["table"]["quality"]["history"]] == [[6], [5]]
        c.transform(
            v, [dict(op="convert", column="level", to="s", scale=3, unitColumn="unit")], error="DOMAIN"
        )
        x = dict(column="level")
        zero = dict(literal="0", type="decimal", unit="1")
        c.transform(
            w,
            [
                dict(
                    op="derive",
                    id="invalid",
                    name="invalid",
                    expr=dict(op="div", args=[x, zero]),
                    floatReview=True,
                )
            ],
            error="DOMAIN",
        )
        c.transform(
            w,
            [dict(op="derive", id="invalid", name="invalid", expr=dict(op="add", args=[x, zero]))],
            error="DIMENSION",
        )
        z = c.transform(
            w,
            [
                dict(op="derive", id="twice", name="twice", expr=dict(op="add", args=[x, x])),
                dict(op="filter", expr=dict(op="notNull", args=[x])),
                dict(op="project", columns=["sample", "twice"]),
                dict(op="sort", keys=["twice"], descending=True),
                dict(op="rename", column="twice", name="Doubled"),
            ],
        )
        assert z["table"]["rows"] == 8 and z["table"]["sample"][0] == ["010", "180"]
        group = c.transform(
            w,
            [
                dict(
                    op="group",
                    keys=["arm"],
                    missing="available_cases",
                    aggregates=[
                        dict(id="n", column="level", fn="count"),
                        dict(id="avg", column="level", fn="mean"),
                    ],
                    floatReview=True,
                )
            ],
        )
        assert group["table"]["sample"][0] == ["A", "3", 11]
        e = c.dataset("Key mapping")
        lookup = dict(format="csv", columns=[col("sample", "id"), col("code", "text")])
        keys = b"sample,code\n001,a\n002,b\n"
        other = c.upload(e, keys, lookup)
        j = [dict(op="join", keys={"sample": "sample"}, cardinality="1:1", how="left", prefix="ref_")]
        joined = c.transform(w, j, right=other["id"])
        assert joined["table"]["quality"]["history"][0]["unmatched"] == 8
        assert joined["table"]["sample"][0][-1] == "a"
        duplicate = c.upload(e, keys + b"002,c\n", lookup)
        c.transform(w, j, right=duplicate["id"], error="DUPLICATE_KEY")
        c.post("/datasets/" + e + "/revoke")
        c.get("/versions/" + joined["id"], expected=404)
        c.get("/versions/" + w["id"])
        columns = [col("id", "id"), col("a", "int64", unit="m"), col("b", "int64", unit="m")]
        source = c.upload(d, b"id,a,b\nX,1,2\nY,3,4\n", dict(format="csv", columns=columns))
        long = dict(op="long", columns=["a", "b"], variable="label", value="value")
        wide = dict(op="wide", keys=["id"], variable="label", value="value", levels=["a", "b"])
        same = c.transform(source, [long, wide])
        assert source["table"]["typed"] == same["table"]["typed"]
        dup = c.upload(d, b"id,a,b\nX,1,2\nX,3,4\n", dict(format="csv", columns=columns))
        c.transform(dup, [long, wide], error="DUPLICATE_PIVOT")
        print("conversion, expression, join, upstream revocation and reshape checks passed")


if __name__ == "__main__":
    main()
