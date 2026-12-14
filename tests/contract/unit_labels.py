"""A row label can describe two measurements even after the first conversion."""

# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path

from ancestry import rows
from client import lab
from formats import col

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "science"))
from shared_units import CHANGES, EXPECTED, LABELS, SOURCE, controls, typed

schema = dict(
    format="csv",
    columns=[
        col("key", "id"),
        *(col(name, "decimal", unit="mixed", nulls=["NA"]) for name in CHANGES),
        col("symbol", "text"),
    ],
)
original = [dict(op="convert", column=name, unitColumn="symbol", to="m", scale=3) for name in CHANGES]
keep = [dict(step, keepUnitLabels=True) for step in original]
expected_digest = "1f336b228da486e29ee4b3a71bfc818798cd908d371571aa7bab080d134cf530"
request = dict(method="moments@1.0.0", response="far", floatReview=True, missing="available_cases")


def source(c):
    return c.upload(c.dataset("Paired lengths"), SOURCE, schema)


def changes(c, v, index, field, disposition="source"):
    history = v["table"]["quality"]["history"][index - 1]
    assert history["version"] == "1.3.0" and history["unitColumn"] == "symbol"
    assert history["unitLabels"] == disposition
    ordinals = CHANGES[field] if disposition == "source" else LABELS
    assert history["changed"] == ordinals and history["changedCount"] == len(ordinals)
    url = "/versions/" + v["id"] + f"/changes?step={index}&kind=changed"
    assert c.get(url)["items"] == ordinals


def check(c, v):
    t = v["table"]
    assert t["sample"] == EXPECTED and t["typed"] == expected_digest
    assert [f.get("unit") for f in t["schema"]["columns"]] == [None, "m", "m", None]
    data = rows(c, v)["items"]
    assert [item["values"] for item in data] == EXPECTED
    assert [item["left"] for item in data] == [[i] for i in range(1, 9)]
    assert data[2]["missing"] == [dict(column=2, kind="sentinel", reason="sentinel")]
    assert data[3]["missing"] == [dict(column=3, kind="sentinel", reason="sentinel")]
    return t["typed"]


def later_cast(c):
    # The second value may only be given a unit after the first conversion.
    # A target label cannot serve as evidence of the source unit even after
    # saving a version or copying the label to a new column.
    cols = list(schema["columns"])
    cols[2] = col("far", "text", nulls=["NA"])
    v = c.upload(c.dataset("Late measurement review"), SOURCE, dict(schema, columns=cols))
    cast = dict(op="cast", column="far", type="decimal", scale=0, unit="mixed")
    replace = original[0]
    b = keep[1]
    c.transform(v, [replace, cast, b], error="UNIT_REVIEW")
    first = c.transform(v, [replace])
    c.transform(first, [cast, b], error="UNIT_REVIEW")
    copy = dict(op="derive", id="alias", name="Earlier labels", expr=dict(column="symbol"))
    c.transform(first, [copy, cast, dict(b, unitColumn="alias")], error="UNIT_REVIEW")
    check(c, c.transform(v, [keep[0], cast, b]))
    print("Three reuses after a late cast refused. Preserved labels matched the original targets")


def run(c):
    controls()
    assert typed() == expected_digest
    v = source(c)
    for first, second in (original, original[::-1]):
        for decision in ({}, {"keepUnitLabels": False}):
            c.transform(v, [dict(first, **decision), second], error="SHARED_UNIT_LABELS")
        c.transform(v, [dict(first, keepUnitLabels=1)], error="STEP_OPTION")
    for order in (keep, keep[::-1]):
        a, b = order
        first = c.transform(v, [a])
        changes(c, first, 1, a["column"])
        together = c.transform(v, order)
        changes(c, together, 1, a["column"])
        changes(c, together, 2, b["column"])
        separate = c.transform(first, [b])
        changes(c, separate, 1, b["column"])
        assert check(c, together) == check(c, separate)
        for prepared in [together, separate]:
            run = c.fit(prepared, request)
            assert run["result"]["counts"] == dict(total=8, selected=8, used=7)
            replay = c.replay(prepared, c.export(run))
            assert replay["result"]["hashes"] == run["result"]["hashes"]
        c.transform(
            first,
            [dict(op="convert", column=a["column"], to="cm", scale=1, keepUnitLabels=True)],
            error="STEP_OPTION",
        )
        # With only one mixed column left, the analyst may replace its
        # labels. A unit label changes even if the number is zero or absent.
        replace = c.transform(first, [dict(b, keepUnitLabels=False)])
        changes(c, replace, 1, b["column"], "target")
        assert replace["table"]["sample"] == [[*r[:-1], "m"] for r in EXPECTED]
    assert c.get("/versions/" + v["id"]) == v
    assert c.get("/versions/" + v["id"] + "/records")["items"][0]["values"] == ["01", "25", "40", "cm"]
    bad = c.upload(v["dataset"], SOURCE.replace(b"75,120,cm", b"75,120,s"), schema)
    issue = c.post("/versions/" + bad["id"] + "/transforms/preview", dict(steps=keep), expected=422)[
        "error"
    ]
    assert issue["code"] == "DOMAIN" and issue["records"] == [8]
    print("Two unit orders, two version layouts, nine refusals, changed labels and four replays passed")


if __name__ == "__main__":
    with lab() as client:
        run(client)
        later_cast(client)
