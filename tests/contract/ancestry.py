# SPDX-License-Identifier: Apache-2.0
"""Independent record, row-link, actor, unit-rule and membership checks."""

import hashlib
import time

from client import Client, lab
from formats import assay_schema, col
from motion import raw, schema
from transform import assay, clean


def rows(c, v, query="", **opts):
    return c.get("/versions/" + v["id"] + "/records" + query, **opts)


def main():
    with lab() as c:
        d = c.dataset("Observations")
        exact = c.upload(d, raw, schema)
        page = rows(c, exact, "?limit=2&offset=4")
        assert page["version"] == exact["id"] and page["total"] == 7
        assert page["items"] == [
            dict(ordinal=5, span=[6, 6], values=["4", "8"]),
            dict(ordinal=6, span=[7, 7], values=["5", None]),
        ]
        assert page["nextOffset"] == 6
        assert rows(c, exact, "?offset=7")["items"] == []
        rows(c, exact, "?offset=4&offset=3", expected=422)
        rows(c, exact, "?limit=201", expected=422)
        negative = c.upload(d, b"time,distance\n-0.003,0.000001\n100,-999999999.999999", schema)
        assert [r["values"] for r in rows(c, negative)["items"]] == [
            ["-0.003", "0.000001"],
            ["100", "-999999999.999999"],
        ]
        wide = c.upload(
            d,
            b'note\n"one\ntwo"\n' + b"z" * 270000 + b"\n",
            dict(format="csv", columns=[col("note", "text")]),
        )
        page = rows(c, wide)
        assert page["items"][0] == dict(ordinal=1, span=[2, 3], values=["one\ntwo"])
        assert page["items"][1]["span"] == [4, 4] and page["items"][1]["clipped"] == [1]
        e = c.dataset("Lookup")
        lookup = c.upload(
            e,
            b"sample,tag\n002,second\n001,first\n",
            dict(format="csv", columns=[col("sample", "id"), col("tag", "text")]),
        )
        v = c.upload(d, assay, assay_schema())
        grant = c.post(
            "/clients",
            dict(grants=["data:read", "data:write"], datasets=[d, e], expires=int(time.time()) + 600),
        )
        client = Client(c.host, bearer=grant["token"])
        steps = clean + [
            dict(op="filter", expr=dict(op="notNull", args=[dict(column="level")])),
            dict(op="sort", keys=["sample"], descending=True),
            dict(op="join", keys={"sample": "sample"}, how="left", cardinality="1:1", prefix="lookup_"),
            dict(op="project", columns=["sample", "level", "lookup_tag"]),
        ]
        out = client.transform(v, steps, right=lookup["id"])
        p = rows(client, out)
        assert p["inputs"] == [v["id"], lookup["id"]]
        assert p["lineage"] == "version-ordinals@1"
        samples = [r["values"][0] for r in p["items"]]
        assert samples == ["010", "008", "007", "006", "005", "003", "002", "001"]
        for r in p["items"]:
            assert r["left"] == [int(r["values"][0])]
        assert p["items"][-2]["right"] == [1] and p["items"][-1]["right"] == [2]
        assert all("right" not in i for i in p["items"][:-2])
        h = out["table"]["quality"]["history"]
        assert len(h) == len(steps)
        for pos, stage in enumerate(h):
            assert stage["author"] == "client:" + grant["client"]["id"]
            assert stage["inputs"] == p["inputs"] and stage["step"] == pos + 1
            assert stage["unitRule"] and len(stage["typed"]) == 64
            assert stage["before"] == (10 if pos < 3 else 8)
        assert h[2]["excludedCount"] == 2 and h[2]["excluded"] == [4, 9]
        assert h[-1]["typed"] == out["table"]["typed"]
        assert h[-2]["unmatched"] == 6 and h[-2]["rightUnmatched"] == 0
        grouped = c.transform(
            v,
            clean
            + [dict(op="group", keys=["arm"], aggregates=[dict(id="n", fn="count", column="level")])],
        )
        groups = rows(c, grouped)["items"]
        for i, ids in enumerate(([1, 2, 3, 4], [5, 6, 7, 8, 9, 10])):
            group = groups[i]["groups"][0]
            assert group["step"] == 3 and group["first"] == ids[0] and group["count"] == len(ids)
            expected = hashlib.sha256("".join(str(j) + "\n" for j in ids).encode()).hexdigest()
            assert group["membership"] == expected
        reshaped = c.transform(
            c.upload(
                d,
                b"id,a,b\nX,1,2\nY,3,4\n",
                dict(
                    format="csv",
                    columns=[col("id", "id"), col("a", "int64", unit="m"), col("b", "int64", unit="m")],
                ),
            ),
            [
                dict(op="long", columns=["a", "b"], variable="name", value="value"),
                dict(op="sort", keys=["value"], descending=True),
                dict(op="wide", keys=["id"], variable="name", value="value", levels=["a", "b"]),
            ],
        )
        assert [(r["left"], r["values"]) for r in rows(c, reshaped)["items"]] == [
            ([2], ["Y", "3", "4"]),
            ([1], ["X", "1", "2"]),
        ]
        limited = c.post(
            "/clients", dict(grants=["data:read"], datasets=[d], expires=int(time.time()) + 600)
        )
        rows(Client(c.host, bearer=limited["token"]), out, expected=404)
        c.post("/datasets/" + e + "/revoke")
        rows(c, out, expected=404)
        rows(client, out, expected=404)
        assert rows(c, v)["total"] == 10
        print(
            "Record spans, exact decimals, clipped fields, actor, membership, reshape, join and ancestor rights passed"
        )


if __name__ == "__main__":
    main()
