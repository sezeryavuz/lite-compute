# SPDX-License-Identifier: Apache-2.0
"""Deliberate, independently specified interpretations and their counterexamples."""

from ancestry import rows
from client import lab
from formats import col


def measured(c, d):
    reason = {
        "NA": "structural",
        "LEFT": "left_censored",
        "-999": "failed_measurement",
        "none": "not_applicable",
        ">80": "right_censored",
    }
    spec = dict(
        format="csv",
        columns=[col("id", "id"), col("x", "decimal", unit="mV", nulls=list(reason), nullReasons=reason)],
    )
    data = b"id,x\n001,1\n002,NA\n003,LEFT\n004,-999\n005,none\n006,>80\n"
    v = c.upload(d, data, spec)
    recs = rows(c, v)["items"]
    assert "missing" not in recs[0]
    for row, r in zip(recs[1:], reason.values(), strict=True):
        assert row["missing"] == [dict(column=2, kind="sentinel", reason=r)]
    recipe = dict(method="describe@1.0.2", response="x", floatReview=True, missing="available_cases")
    denied = c.post("/versions/" + v["id"] + "/preview", recipe, expected=422)
    assert denied["error"]["code"] == "CENSORED"
    profile = c.fit(v, dict(method="profile@1.0.1", columns=["x"]))
    assert profile["result"]["counts"]["total"] == 6
    assert profile["result"]["exclusions"]["reasons"]["x"] == dict.fromkeys(reason.values(), 1)
    c.transform(
        v,
        [dict(op="derive", id="s", name="s", expr=dict(op="abs", args=[dict(column="x")]))],
        error="CENSORED",
    )
    c.transform(
        v,
        [
            dict(
                op="group",
                keys=[],
                floatReview=True,
                missing="available_cases",
                aggregates=[dict(id="avg", column="x", fn="mean")],
            )
        ],
        error="CENSORED",
    )
    bad = dict(
        spec, columns=[spec["columns"][0], dict(spec["columns"][1], nullReasons={"typo": "structural"})]
    )
    c.upload(d, data, bad, bad="NULL_REASON")
    ordinary = dict(
        spec, columns=[spec["columns"][0], dict(spec["columns"][1], nullReasons={"NA": "structural"})]
    )
    other = c.upload(d, data, ordinary)
    assert other["table"]["typed"] == v["table"]["typed"]
    profile2 = c.fit(other, dict(method="profile@1.0.1", columns=["x"]))
    assert profile["result"]["hashes"]["nulls"] != profile2["result"]["hashes"]["nulls"]
    assert profile2["result"]["exclusions"]["reasons"]["x"] == {"structural": 1, "sentinel": 4}
    prepared = c.transform(v, [dict(op="project", columns=["x", "id"]), dict(op="sort", keys=["id"])])
    assert rows(c, prepared)["items"][4]["missing"] == [
        dict(column=1, kind="sentinel", reason="not_applicable")
    ]
    derived_profile = c.fit(prepared, dict(method="profile@1.0.1", columns=["x"]))
    assert derived_profile["result"]["exclusions"]["reasons"]["x"] == dict.fromkeys(reason.values(), 1)
    lookup = c.upload(
        d,
        b"id,tag\n001,ok\n002,no\n",
        dict(
            format="csv",
            columns=[
                col("id", "id"),
                col("tag", "text", nulls=["no"], nullReasons={"no": "failed_measurement"}),
            ],
        ),
    )
    joined = c.transform(
        v,
        [dict(op="join", keys={"id": "id"}, cardinality="1:1", how="left", prefix="ref_")],
        right=lookup["id"],
    )
    marked = rows(c, joined)["items"]
    assert marked[1]["missing"] == [
        dict(column=2, kind="sentinel", reason="structural"),
        dict(column=3, kind="sentinel", reason="failed_measurement"),
    ]
    assert marked[2]["missing"][-1] == dict(column=3, kind="absent", reason="structural")
    stack = [dict(op="long", columns=["a", "b"], variable="label", value="value")]
    unstack = [dict(op="wide", keys=["id"], variable="label", value="value", levels=["a", "b"])]
    for mixed in [True, False]:
        header = [col("id", "id")] + [
            col(
                k,
                "decimal",
                unit="1",
                nulls=["ND"],
                nullReasons={"ND": "left_censored" if k == "b" or not mixed else "structural"},
            )
            for k in ("a", "b")
        ]
        table = c.upload(d, b"id,a,b\ns1,1,ND\ns2,ND,0\n", dict(format="csv", columns=header))
        if mixed:
            c.transform(table, stack, error="INTERPRETATION")
            continue
        restored = rows(c, c.transform(table, stack + unstack))["items"]
        assert [row["missing"] for row in restored] == [
            [dict(column=i, kind="sentinel", reason="left_censored")] for i in (3, 2)
        ]
    jsondata = b'{}\n{"x":null}\n{"x":""}\n'
    jsonspec = dict(format="jsonl", columns=[col("x", "text", nulls=[""])], missingKeys=True)
    cells = rows(c, c.upload(d, jsondata, jsonspec))["items"]
    assert [r["missing"][0]["kind"] for r in cells] == ["absent", "null", "blank"]


def instants(c, d):
    stamp = dict(
        format="csv",
        columns=[col("at", "timestamp", format="RFC3339"), col("when", "date", format="YYYY-MM-DD")],
    )
    data = (
        b"at,when\n2024-02-29T23:59:59.123456-06:00,2024-02-29\n2024-03-01T05:59:59.123456Z,2024-03-01\n"
    )
    v = c.upload(d, data, stamp)
    records = rows(c, v)["items"]
    assert [r["offsets"] for r in records] == [{"at": "-06:00"}, {"at": "Z"}]
    for row in records:
        assert row["values"][0] == "2024-03-01T05:59:59.123456+00:00"
    w = c.transform(v, [dict(op="sort", keys=["at"])])
    assert v["table"]["typed"] == w["table"]["typed"]
    assert [r["left"] for r in rows(c, w)["items"]] == [[1], [2]]
    assert [r["offsets"] for r in rows(c, w)["items"]] == [{"at": "-06:00"}, {"at": "Z"}]
    for offset in [b"+01:60", b"-24:00", b"-00:00", b"0Z", b""]:
        c.upload(d, data.replace(b"-06:00", offset), stamp, bad="TIMEZONE")


# Two different offsets represent the same instant. They must survive
# conversion, copying and reordering even though the typed instants agree.
clock_source = (
    b'{"stamp":"2024-12-01T13:00:30.001-03:30","dist":"1.2"}\n'
    b'{"stamp":"none","dist":"NA"}\n'
    b'{"stamp":"2024-12-01T16:30:30.001Z","dist":""}\n'
    b'{"stamp":null,"dist":null}\n{}\n'
)
clock_schema = dict(
    format="jsonl",
    missingKeys=True,
    columns=[
        col("stamp", "text", nulls=["none"], nullReasons={"none": "not_applicable"}),
        col(
            "dist",
            "decimal",
            unit="m",
            scale=1,
            nulls=["NA", ""],
            nullReasons={"NA": "failed_measurement", "": "structural"},
        ),
    ],
)
clock_steps = [
    dict(op="cast", column="stamp", type="timestamp", format="RFC3339"),
    dict(op="derive", id="at", name="Instant", expr=dict(column="stamp")),
    dict(op="derive", id="y", name="Distance", expr=dict(prefix=[dict(column="dist")]), scale=1),
]
clock_profile = dict(method="profile@1.0.1", columns=["stamp", "dist", "at", "y"])
clock_reasons = dict(not_applicable=1, null=1, absent=1)
distance_reasons = dict(failed_measurement=1, structural=1, null=1, absent=1)


def check_copies(c, w):
    records = rows(c, w)["items"]
    assert len(records) == 5
    instant = "2024-12-01T16:30:30.001000+00:00"
    for index, offset in [(0, "-03:30"), (2, "Z")]:
        item = records[index]
        assert item["values"][0] == item["values"][2] == instant
        assert item.get("offsets") == {"stamp": offset, "at": offset}
    assert (
        [r["values"][1] for r in records]
        == [r["values"][3] for r in records]
        == ["1.2", None, None, None, None]
    )
    assert "missing" not in records[0]
    for index, notes in [
        (1, [("sentinel", "not_applicable"), ("sentinel", "failed_measurement")]),
        (2, [None, ("blank", "structural")]),
        (3, [("null", "null"), ("null", "null")]),
        (4, [("absent", "absent"), ("absent", "absent")]),
    ]:
        item = records[index]
        if index != 2:
            assert "offsets" not in item
        assert item["missing"] == [
            dict(column=i, kind=note[0], reason=note[1]) for i, note in enumerate(notes * 2, 1) if note
        ]
    result = c.fit(w, clock_profile)
    assert result["result"]["exclusions"]["reasons"] == dict(
        stamp=clock_reasons, at=clock_reasons, dist=distance_reasons, y=distance_reasons
    )
    return result


def copies(c, d):
    v = c.upload(d, clock_source, clock_schema)
    w = c.transform(v, clock_steps)
    check_copies(c, w)
    last = w["table"]["quality"]["history"]
    for audit, step in zip(last, w["transform"]["steps"], strict=True):
        assert audit["version"] == "1.7.0"
        assert audit["annotationRule"] == step["annotationRule"] == "field-annotations@1"
    again = c.transform(v, w["transform"]["steps"])
    assert rows(c, again)["items"] == rows(c, w)["items"]
    for step in clock_steps:
        c.transform(v, [dict(step, annotationRule="drop")], error="ANNOTATION_REVIEW")
    # A copy of a typed timestamp must not acquire a synthetic UTC offset
    # when its value passes through a second conversion or another version.
    recast = dict(clock_steps[0], column="at")
    reorder = dict(op="project", columns=["y", "at"])
    copy = c.transform(w, [recast, reorder, dict(op="sort", keys=["at"])])
    records = rows(c, copy)["items"]
    assert [r["left"] for r in records] == [[1], [3], [2], [4], [5]]
    assert [r.get("offsets") for r in records] == [{"at": "-03:30"}, {"at": "Z"}, None, None, None]
    assert records[1]["missing"] == [dict(column=1, kind="blank", reason="structural")]
    assert records[2]["missing"] == [
        dict(column=1, kind="sentinel", reason="failed_measurement"),
        dict(column=2, kind="sentinel", reason="not_applicable"),
    ]
    # The source of a computed missing value is a different question.
    derived = dict(clock_steps[-1], expr=dict(op="abs", args=[dict(column="dist")]))
    calculated = c.transform(v, [derived])
    assert "annotationRule" not in calculated["transform"]["steps"][0]
    assert rows(c, calculated)["items"][1]["missing"][-1] == dict(column=3, kind="null", reason="null")
    c.transform(v, [dict(derived, annotationRule="field-annotations@1")], error="ANNOTATION_REVIEW")
    print(
        "Copied fields, source offsets, four missing kinds, two syntaxes, recast and calculated null checked"
    )


def decimals(c, d):
    spec = dict(format="csv", floatReview=True, columns=[col("x", "float64", unit="1")])
    for fields in [
        b"9007199254740992\n9007199254740993",
        b"1\n1.0000000000000001",
        b"0.1\n0.10000000000000001",
    ]:
        error = c.upload(d, b"x\n" + fields + b"\n", spec, bad="COLLAPSED_VALUES")
        assert sorted(error["error"]["records"]) == [1, 2]
    valid = c.upload(d, b"x\n1.0\n1.00\n1.01e0\n-0\n0.000\n", spec)
    assert valid["table"]["quality"]["missing"][0]["binaryRounding"] == 1
    assert valid["table"]["quality"]["binary64Distinct"] == {"x": 3}
    extreme = c.upload(d, b"x\n1e-305\n1e308\n", spec)
    assert extreme["table"]["rows"] == 2


if __name__ == "__main__":
    with lab() as c:
        d = c.dataset("Interpretations")
        measured(c, d)
        instants(c, d)
        decimals(c, d)
        copies(c, d)
        print(
            "Missingness reasons, censoring guard, original offsets, subsecond precision and binary64 distinctions passed"
        )
