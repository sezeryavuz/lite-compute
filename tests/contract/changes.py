# SPDX-License-Identifier: Apache-2.0
"""An audit step refers to its immediate input, not the final table."""

from client import lab, sha
from domain import col, source
from membership import plane, walk


def prepare(c):
    rows = [(i, str(i), "yes" if i % 2 else "no") for i in range(1, 145)]
    v = source(
        c, rows, [col("key", "int64", unit="1"), col("x", "text"), col("keep", "text")], "Ordinal changes"
    )
    right = source(
        c,
        [(j * 3, "tag") for j in range(1, 101)],
        [col("k", "int64", unit="1"), col("tag", "text")],
        "Lookup",
    )
    steps = [
        dict(op="cast", column="x", type="int64", unit="s"),
        dict(op="sort", keys=["key"], descending=True),
        dict(
            op="filter", expr=dict(op="eq", args=[dict(column="keep"), dict(literal="yes", type="text")])
        ),
        dict(op="join", how="inner", keys={"key": "k"}, cardinality="1:1", prefix="from_"),
    ]
    return v, right, steps


def run(c):
    v, right, steps = prepare(c)
    w = c.transform(v, steps, right=right["id"])
    # The sort is descending. The filter drops the even keys, now at
    # odd positions. The join keeps the remaining multiples of three.
    after = [k for k in range(143, 0, -2)]
    matching = [k for k in after if k % 3 == 0]
    assert len(matching) == w["table"]["rows"] == 24
    assert [int(row[0]) for row in w["table"]["sample"]] == matching[:12]
    audit = w["table"]["quality"]["history"]
    left = [i for i, k in enumerate(after, 1) if k % 3 != 0]
    other = [i for i in range(1, 101) if 3 * i not in matching]
    checks = [
        (1, "changed", 144, list(range(1, 145))),
        (2, "moved", 144, list(range(1, 145))),
        (3, "excluded", 144, list(range(1, 145, 2))),
        (4, "unmatched", 72, left),
        (4, "rightUnmatched", 100, other),
    ]
    raw = b""
    root = "/versions/" + w["id"] + "/changes?"
    for step, kind, total, members in checks:
        record = audit[step - 1]
        assert record["version"] == ("1.5.0" if step == 4 else "1.2.0")
        if step == 4:
            assert record["keyRule"] == "nonblank-exact@1"
        assert record[kind + "Count"] == len(members)
        assert record[kind + "Sample"] == members[:64]
        encoded = plane(members, total)
        assert record["maps"][kind] == dict(
            rows=total, count=len(members), offset=len(raw), sha256=sha(encoded)
        )
        raw += encoded
        walk(c, root + "step=" + str(step) + "&", {kind: members}, total)
    assert w["membership"]["sha256"] == sha(raw)
    assert w["membership"]["bytes"] == len(raw)
    assert audit[1]["changedCount"] == 0
    assert audit[2]["excludedCount"] == 72 and audit[3]["excludedCount"] == 48
    assert audit[3]["unmatched"] == 48 and audit[3]["rightUnmatched"] == 76
    for q in (
        "step=1&kind=missing",
        "step=5&kind=changed",
        "kind=moved",
        "step=2&kind=moved&limit=201",
        "step=1&step=2&kind=moved",
        "step=-1&kind=changed",
    ):
        c.get(root + q, expected=422)
    run = c.fit(w, dict(method="moments@1.0.0", response="x", floatReview=True))
    assert c.replay(w, c.export(run))["result"]["hashes"] == run["result"]["hashes"]
    same = c.transform(v, [dict(op="sort", keys=["key"])])
    walk(c, "/versions/" + same["id"] + "/changes?step=1&", {"moved": []}, 144)
    dup = source(c, [(1, "A"), (2, "B"), (1, "C")], [col("k", "int64", unit="1"), col("tag", "text")])
    fault = c.post(
        "/versions/" + v["id"] + "/transforms/preview",
        dict(steps=steps[3:], right=dup["id"]),
        expected=422,
    )["error"]
    assert (
        fault["code"] == "DUPLICATE_KEY"
        and fault["records"] == [1, 3]
        and "lookup" in fault["message"].lower()
    )
    c.post("/datasets/" + right["dataset"] + "/revoke")
    c.get(root + "step=1&kind=changed", expected=404)
    print(
        "Full cast, moved, excluded and unmatched sets on both inputs, duplicate locations, replay and revocation passed"
    )


if __name__ == "__main__":
    with lab() as c:
        run(c)
