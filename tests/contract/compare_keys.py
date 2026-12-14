# SPDX-License-Identifier: Apache-2.0
"""Expected keyed changes are fixed by hand before the service reads the fixtures."""

from client import lab
from formats import col
from matching import decimal_cast

BASE = [(f"{i:03}", i, "A") for i in range(1, 6)]
CHANGED = [("003", 30, "A"), ("002", 2, "A"), ("001", 1, "A"), ("004", 4, "A"), ("006", 6, "A")]
EXPECTED = [
    (1, 3, "moved", "ordinal", 1, 3),
    (3, 1, "moved", "ordinal", 3, 1),
    (3, 1, "value", "y", "3", "30"),
    (5, None, "removed", "ordinal", 5, None),
    (None, 5, "added", "ordinal", None, 5),
]


def study(c):
    dataset = c.dataset("Measurement match")

    def fit(rows, *, key="text", unit="m", wide=0):
        extra = [col("v" + str(i), "text") for i in range(wide)]
        cols = [
            col("sample", key, **({"unit": "1"} if key == "int64" else {})),
            col("y", "int64", unit=unit),
            col("note", "text"),
            *extra,
        ]
        header = ",".join(col["id"] for col in cols)
        records = [",".join([str(k), str(y), row] + [row] * wide) for k, y, row in rows]
        b = ("\n".join([header, *records]) + "\n").encode()
        v = c.upload(dataset, b, dict(format="csv", columns=cols))
        return c.fit(
            v, dict(method="profile@1.0.1", columns=["y"], design=dict(kind="unknown", unitKey="sample"))
        )

    def compare(a, b):
        d = c.get("/runs/" + a["id"] + "/compare?with=" + b["id"])
        assert len(d["sampleEdits"]) <= 64
        return d["rowChanges"]

    first = fit(BASE)
    result = compare(first, fit(CHANGED))
    assert result["key"] == "sample" and not result["truncated"] and result["changed"] == 5
    records = [
        (r["record"], r["otherRecord"], r.get("operation", "value"), r["column"], r["before"], r["after"])
        for r in result["edits"]
    ]
    assert records == EXPECTED, records
    duplicate = compare(first, fit([*BASE[:-1], ("001", 5, "A")]))
    assert duplicate["key"] is None and duplicate["alignment"] == "non_unique"
    assert duplicate["changed"] == 1 and duplicate["edits"][0]["after"] == "001"
    different = compare(first, fit([(i, i, "B") for i in range(1, 6)], key="int64", unit="cm"))
    assert different["key"] is None and different["alignment"] == "incompatible"
    assert different["skipped"] == [dict(column="sample", reason="type"), dict(column="y", reason="unit")]
    assert different["changed"] == 5 and all(e["column"] == "note" for e in different["edits"])
    # Anonymous observations cannot be paired across files, even if the
    # same blank occurs exactly once. Compare records at their positions.
    for blank in ("", "  ", "\t", "\u2003", "\u00a0"):
        previous = fit([(blank, 1, "A"), ("S", 2, "A")])
        current = fit([("S", 2, "A"), (blank, 5, "A")])
        diff = compare(previous, current)
        assert diff["alignment"] == "non_unique" and diff["key"] is None
        assert diff["changed"] == 4 and all(e["record"] == e["otherRecord"] for e in diff["edits"])
    real = compare(fit([("1", 1, "A"), (" 1", 2, "A")]), fit([(" 1", 2, "A"), ("1", 1, "A")]))
    assert real["alignment"] == "unique" and real["changed"] == 2
    # A Unicode prefix can hide the meaningful suffix. Compare the full value.
    prefix = "Ω" * 300
    past = fit([("001", 1, prefix + "L"), *BASE[1:]])
    present = fit([("001", 1, prefix + "R"), *BASE[1:]])
    row = compare(past, present)["edits"][0]
    assert row["column"] == "note" and row["beforeClipped"] and row["afterClipped"]
    assert row["before"] == row["after"] == "Ω" * 256
    for n in (64, 65):
        before = fit([(i, i, "A") for i in range(n)], key="int64")
        after = fit([(i, i, "B") for i in range(n)], key="int64")
        diff = compare(before, after)
        assert diff["changed"] == n and diff["truncated"] == (n > 64)
        assert [e["record"] for e in diff["edits"]] == list(range(1, 65))
    before = fit(BASE, wide=44)
    after = fit([(k, y, "B") for k, y, _ in BASE], wide=44)
    d = compare(before, after)
    assert d["changed"] == 225 and d["truncated"] and len(d["edits"]) == 64
    assert d["edits"][44]["column"] == "v43" and d["edits"][45]["record"] == 2
    print(
        "Unique keys, duplicate fallback, insert, delete, reorder, incompatible fields and exact edit counts passed"
    )


def numeric(c):
    d = c.dataset("Adjacent specimen identifiers")

    def pair(kind):
        fields = [col("subject", kind, unit="1"), col("note", "text")]
        return [
            c.upload(
                d,
                f"subject,note\n{key},{value}\n".encode(),
                dict(format="csv", columns=fields, floatReview=kind == "float64"),
            )
            for key, value in [(2**53 + 1, "U"), (2**53, "W")]
        ]

    def compare(left, right):
        profile = dict(
            method="profile@1.0.1", columns=["subject"], design=dict(kind="unknown", unitKey="subject")
        )
        a, b = [c.fit(v, profile) for v in (left, right)]
        return c.get("/runs/" + a["id"] + "/compare?with=" + b["id"])

    rounded = pair("float64")
    cast = [c.transform(v, [decimal_cast]) for v in rounded]
    exact = pair("decimal")
    for a, b in (rounded, cast, [exact[0], cast[1]], [cast[0], exact[1]]):
        result = compare(a, b)
        diff = result["rowChanges"]
        assert diff["alignment"] == "unverified" and diff["key"] is None
        assert "positions only" in result["basis"]
        assert all(e["record"] == e["otherRecord"] for e in diff["edits"])
        assert diff["changed"] == (2 if a is exact[0] else 1)
    diff = compare(*exact)["rowChanges"]
    assert diff["alignment"] == "unique" and diff["changed"] == 2
    assert [e["operation"] for e in diff["edits"]] == ["removed", "added"]
    print("Rounded, recast, one-sided and two exact comparison keys checked")


if __name__ == "__main__":
    with lab() as c:
        study(c)
        numeric(c)
