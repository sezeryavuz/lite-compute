"""A present string is not necessarily an identified sampling or linking unit."""

# SPDX-License-Identifier: Apache-2.0
from ancestry import rows
from client import lab
from domain import fit, independent, method_id, source
from formats import col
from matching import link, mixed, spread, visits

pairs = dict(kind="paired", unitKey="subject", independent=True, allocation="specimen", visit="visit")
request = dict(
    method=method_id("paired"),
    contrast=["pre", "post"],
    response="reading",
    design=pairs,
    group="visit",
    floatReview=True,
)


def named(c, key="", kind="id", null=False):
    c1 = col("subject", kind, **(dict(nulls=[""]) if null else {}))
    if kind in ("category", "ordered"):
        c1.update(levels=[key, "2", "3"], reference="2")
    fields = [c1, col("visit", "text"), col("reading", "int64", unit="s")]
    data = [
        (k, v, qty) for k, x in ((key, 2), ("2", 3), ("3", 4)) for v, qty in [("pre", x), ("post", 1)]
    ]
    return source(c, data, fields, title="Visit identity")


profile = dict(
    method="profile@1.0.1",
    columns=["subject", "reading"],
    group="visit",
    design=dict(kind="unknown", unitKey="subject"),
)


def check_counts(c, v):
    # Each named participant appears twice, with one visit per group.
    # The two unnamed records contain actual strings, not declared nulls.
    run = c.fit(v, profile)
    e = run["result"]["estimates"]
    assert run["result"]["counts"] == dict(total=6, selected=6, used=6)
    assert (e["distinctUnits"], e["duplicates"], e["unknownUnitKeys"]) == (2, 2, 2)
    assert e["complete"] == 6 and e["missing"] == dict(subject=0, reading=0)
    assert e["patterns"] == [dict(columns=[], n=6)]
    cell = dict(
        complete=3,
        distinctUnits=2,
        duplicates=0,
        unknownUnitKeys=1,
        records=3,
        missing=dict(subject=0, reading=0),
    )
    assert e["byGroup"] == dict(pre=cell, post=cell)


def check_pair(c, key, kind):
    v = named(c, key, kind)
    check_counts(c, v)
    first = rows(c, v)["items"][0]
    assert first["values"] == [key, "pre", "2"] and not first.get("missing")
    p = "/versions/" + v["id"]
    for recipe in [request, dict(request, method=method_id("signed_rank"), precision=0, symmetry=True)]:
        failure = c.post(p + "/preview", recipe, expected=422)["error"]
        assert failure["code"] == "UNIT_KEY" and failure["column"] == "subject"
        assert 1 in failure["records"]
    c.transform(v, [spread], error="PIVOT_KEY")
    # Explicitly selecting known participants leaves two differences 2 and 3.
    selected = dict(request, where=[dict(column="subject", op="ne", value=key)])
    run = c.fit(v, selected)
    assert run["result"]["counts"] == dict(total=6, selected=4, used=4)
    assert run["result"]["estimates"]["estimate"] == 2.5
    assert run["environment"]["samplingKeys"] == "nonblank@1"
    assert fit(c, v, "moments", response="reading")["groups"]["all"]["sum"] == 12


def check_profile(c):
    v = visits(c, mixed, col("subject", "int64", unit="mixed"))
    fail = c.post("/versions/" + v["id"] + "/preview", profile, expected=422)["error"]
    assert (fail["code"], fail["column"]) == ("UNIT_KEY", "subject")
    assert c.fit(v, dict(profile, design=dict(kind="unknown")))["result"]["estimates"]["complete"] == 4
    v = named(c, "", null=True)
    e = c.fit(v, profile)["result"]["estimates"]
    assert (e["complete"], e["missing"]["subject"], e["unknownUnitKeys"]) == (4, 2, 2)
    # No implicit trimming, normalization or harmonization of identifiers.
    v = named(c, " 2")
    e = c.fit(v, profile)["result"]["estimates"]
    assert (e["distinctUnits"], e["duplicates"], e["unknownUnitKeys"]) == (3, 3, 0)


def check_single(c):
    fields = [col("subject", "id"), col("reading", "int64", unit="s", nulls=["NA"])]
    v = source(c, [("0001", 1), (" ", "NA"), ("0003", 2)], fields)
    single = dict(
        method=method_id("one"),
        design=dict(independent, unitKey="subject"),
        response="reading",
        null="0",
        nullUnit="s",
        floatReview=True,
        missing="complete_cases",
    )
    err = c.post("/versions/" + v["id"] + "/preview", single, expected=422)["error"]
    assert (err["code"], err["column"]) == ("UNIT_KEY", "subject")
    assert set(err["records"]) == {2}
    # Numeric 0 and signed observations are actual keys.
    ids = source(c, [(0, 1), (-1, 2), (1, 3)], [col("subject", "int64", unit="1"), fields[1]])
    assert c.fit(ids, single)["result"]["estimates"]["estimate"] == 2


def check_join(c):
    fields = [col("subject", "id"), col("tag", "text")]
    a = source(c, [("01", "L"), ("", "empty")], fields)
    b = source(c, [("", "empty"), ("01", "R")], fields)
    c.transform(a, [link], right=b["id"], error="JOIN_KEY")
    c.transform(a, [dict(link, keyRule="allow")], right=b["id"], error="JOIN_KEY")
    # An explicitly missing key remains unmatched. Preserve exact spelling
    # and leading zeros on other records. Whitespace around a name matters.
    marked = [dict(fields[0], nulls=[""]), fields[1]]
    a = source(c, [("01", "L"), ("", "empty"), (" 1", "spaced")], marked)
    b = source(c, [("", "empty"), ("1", "unspaced"), ("01", "R")], marked)
    j = c.transform(a, [link], right=b["id"])
    items = rows(c, j)["items"]
    assert [r["values"][-1] for r in items] == ["R", None, None]
    assert [r.get("right") for r in items] == [[3], None, None]
    audit = j["table"]["quality"]["history"][0]
    assert j["transform"]["steps"][0]["keyRule"] == audit["keyRule"] == "nonblank-exact@1"
    assert audit["leftNullKeys"] == audit["rightNullKeys"] == 1


if __name__ == "__main__":
    with lab() as c:
        for key, kind in [
            ("", "id"),
            (" ", "text"),
            ("\t", "id"),
            ("\u2003", "category"),
            ("\u00a0", "ordered"),
        ]:
            check_pair(c, key, kind)
        check_profile(c)
        check_single(c)
        check_join(c)
        print(
            "Five kinds of blank keys, group counts, paired visits, one-sample eligibility, exact joins and missing keys checked"
        )
