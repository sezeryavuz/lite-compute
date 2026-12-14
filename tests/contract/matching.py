"""Exact linking, incomplete pivot keys and a cross-file rounding collision."""

# SPDX-License-Identifier: Apache-2.0
from ancestry import rows
from client import lab
from formats import col

spread = dict(op="wide", keys=["subject"], variable="visit", value="reading", levels=["pre", "post"])
link = dict(op="join", keys={"subject": "subject"}, cardinality="1:1", how="left", prefix="ref_")
decimal_cast = dict(op="cast", column="subject", type="decimal", scale=0)
mixed = b"subject,visit,reading,units\n1,pre,2,m\n1,post,97,cm\n2,pre,1,m\n2,post,4,m\n"
unknown = b"subject,visit,reading,units\n,pre,2,m\n,post,97,m\nS1,pre,1,m\nS1,post,4,m\n"


def visits(c, raw=unknown, key=None):
    key = key or col("subject", "id", nulls=[""])
    cols = [key, col("visit", "text"), col("reading", "int64", unit="s"), col("units", "text")]
    return c.upload(c.dataset("Two visits"), raw, dict(format="csv", columns=cols))


def locations(c, v, step, code, column, expected):
    path = "/versions/" + v["id"] + "/transforms"
    result = c.post(path + "/preview", dict(steps=[step]), expected=422)["error"]
    assert result["code"] == code and result["column"] == column
    assert result.get("records", []) == expected
    assert result["retryable"] is False
    check = c.get("/datasets/" + v["dataset"] + "/versions")
    assert [item["id"] for item in check["items"]] == [v["id"]]


def check_reshape(c):
    v = visits(c)
    locations(c, v, spread, "PIVOT_KEY", "subject", [1])
    c.transform(v, [dict(spread, keyRule="ignore")], error="PIVOT_KEY")
    complete = dict(op="filter", expr=dict(op="notNull", args=[dict(column="subject")]))
    w = c.transform(v, [complete, spread])
    assert rows(c, w)["items"] == [dict(ordinal=1, left=[3, 4], values=["S1", "1", "4"])]
    assert w["transform"]["steps"][1] == dict(spread, keyRule="complete-exact@1")
    history = w["table"]["quality"]["history"]
    assert history[0]["excluded"] == [1, 2]
    assert history[1]["keyRule"] == "complete-exact@1" and history[1]["version"] == "1.4.0"
    # A missing measurement is allowed. A missing part of a composite
    # participant key must never be borrowed from another record.
    items = b"subject,visit,reading,units\n01,pre,5,m\n02,post,9,m\n,post,7,m\n"
    bad = visits(c, items)
    locations(c, bad, dict(spread, keys=["units", "subject"]), "PIVOT_KEY", "subject", [3])
    # Missing in JSON via an absent field or an explicit null.
    for value in (b'{"subject":null,', b"{"):
        raw = b'[{"subject":"S1","visit":"pre","reading":2},' + value + b'"visit":"post","reading":3}]'
        cols = [col("subject", "id"), col("visit", "text"), col("reading", "int64", unit="s")]
        v = c.upload(c.dataset("JSON visits"), raw, dict(format="json", missingKeys=True, columns=cols))
        locations(c, v, spread, "PIVOT_KEY", "subject", [2])
    labels = visits(c, mixed, col("subject", "int64", unit="mixed"))
    locations(c, labels, spread, "PIVOT_KEY", "subject", [])
    conversion = dict(op="convert", column="subject", unitColumn="units", to="m", scale=2)
    clean = c.transform(labels, [conversion, spread])
    actual = rows(c, clean)["items"]
    assert [x["values"] for x in actual] == [
        ["1.00", "2", None],
        ["0.01", None, "97"],
        ["2.00", "1", "4"],
    ]
    assert [x["left"] for x in actual] == [[1], [2], [3, 4]]
    assert [x["missing"] for x in actual[:2]] == [
        [dict(column=i, kind="absent", reason="structural")] for i in (3, 2)
    ]
    assert (
        c.transform(labels, [conversion, dict(spread, keyRule="complete-exact@1")])["table"]["typed"]
        == clean["table"]["typed"]
    )
    censored = visits(
        c, mixed, col("subject", "int64", unit="m", nulls=["ND"], nullReasons={"ND": "left_censored"})
    )
    locations(c, censored, spread, "PIVOT_KEY", "subject", [])
    duplicate = visits(c, mixed.replace(b"1,post", b"1,pre"))
    locations(c, duplicate, spread, "DUPLICATE_PIVOT", "visit", [1, 2])
    return clean


def pair(c, kind, first):
    label, number = ("L", 2**53 + 1) if first else ("R", 2**53)
    raw = f"subject,note\n{number},{label}\n".encode()
    fields = [col("subject", kind, unit="s"), col("note", "text")]
    return c.upload(
        c.dataset("Adjacent integers"),
        raw,
        dict(format="csv", floatReview=kind == "float64", columns=fields),
    )


def check_link(c):
    # Distinct integers round together but each column alone has one value.
    assert 2**53 + 1 != 2**53 and float(2**53 + 1) == float(2**53)
    a, b = [pair(c, "float64", first) for first in (True, False)]
    assert a["table"]["quality"]["missing"][0]["binaryRounding"] == 1
    c.transform(a, [link], right=b["id"], error="MATCH_PRECISION")
    clean, other = [pair(c, "decimal", first) for first in (True, False)]
    x, y = [c.transform(v, [decimal_cast]) for v in (a, b)]
    c.transform(a, [decimal_cast, link], right=other["id"], error="MATCH_PRECISION")
    c.transform(x, [link], right=other["id"], error="MATCH_PRECISION")
    c.transform(clean, [link], right=y["id"], error="MATCH_PRECISION")
    c.transform(x, [link], right=y["id"], error="MATCH_PRECISION")
    joined = c.transform(clean, [link], right=other["id"])
    record = rows(c, joined)["items"][0]
    assert record["values"] == [str(2**53 + 1), "L", None] and "right" not in record
    event = joined["table"]["quality"]["history"][0]
    assert event["unmatched"] == event["rightUnmatched"] == 1
    # Exact keys can still attach binary64 measures as ordinary data.
    raw = b"subject,x\n09,0.1\n02,0.3\n"
    spec = dict(
        format="csv", floatReview=True, columns=[col("subject", "id"), col("x", "float64", unit="s")]
    )
    left = c.upload(c.dataset("Keyed measurements"), raw, spec)
    right = c.upload(c.dataset("Reversed rows"), b"subject,x\n02,0.4\n09,0.9\n", spec)
    result = c.transform(left, [link], right=right["id"])
    assert [r["right"] for r in rows(c, result)["items"]] == [[2], [1]]
    req = dict(method="moments@1.0.0", response="ref_x", floatReview=True)
    run = c.fit(result, req)
    assert c.replay(result, c.export(run))["verification"]["state"] == "exact match"


if __name__ == "__main__":
    with lab() as c:
        check_reshape(c)
        check_link(c)
        print(
            "Pivot membership, missing and mixed keys, adjacent integers, cast history and exact replay passed"
        )
