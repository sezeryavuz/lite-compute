"""Binary64 zeros have one numeric value. Spelled text levels have exact identities."""

# SPDX-License-Identifier: Apache-2.0
from client import lab, sha
from domain import close, col, fit, independent, method_id, preview_error

sample = b"id,x,y\n1,-0,2\n2,0,4\n3,-0.0,3\n4,+0.0,6\n"
labels = b"id,x,y\n1,-0.0,2\n2,0.0,4\n3,-0.0,3\n4,0.0,6\n"
direction = dict(
    group="x",
    response="y",
    design=independent,
    contrast=["-0.0", "0.0"],
    alternative="two-sided",
    confidence="0.95",
)
counts = dict(method=method_id("frequency"), response="x")
summary = dict(method=method_id("describe"), group="x", response="y", floatReview=True)


def zeroes(c, data=sample, *, text=False):
    x = col("x", "text") if text else col("x", "float64", unit="1")
    columns = [col("id", "id"), x, col("y", "int64", unit="m")]
    schema = dict(format="csv", columns=columns)
    if not text:
        schema["floatReview"] = True
    v = c.upload(c.dataset("Exact labels" if text else "Signed zeros"), data, schema)
    assert v["raw"]["sha256"] == sha(data)
    return v


def average(run):
    # sum = 15, sum of squares = 65, centred sum of squares = 35/4.
    result = run["result"]
    assert result["exclusions"]["byGroup"] == {"0.0": {"selected": 4, "used": 4}}
    groups = result["estimates"]["groups"]
    assert list(groups) == ["0.0"] and groups["0.0"]["n"] == 4
    g = groups["0.0"]
    close([g["mean"], g["variance"], g["median"]], [15 / 4, 35 / 12, 7 / 2])


def check(c):
    v = zeroes(c)
    where = [dict(column="x", op="eq", value="0", unit="1")]
    close(fit(c, v, "norm", x="y", where=where)["value"], 65**0.5)
    r = c.fit(v, summary)
    average(r)
    assert r["environment"]["numericLevels"] == "equal-zero@1"
    assert c.get("/jobs/" + r["job"])["numericLevels"] == "equal-zero@1"
    fresh = c.replay(v, c.export(r))
    average(fresh)
    assert fresh["result"]["hashes"] == r["result"]["hashes"]
    profile = fit(c, v, "profile", group="x", columns=["y"], design=dict(kind="unknown", unitKey="id"))
    assert list(profile["byGroup"]) == ["0.0"]
    group = profile["byGroup"]["0.0"]
    assert group["records"] == group["distinctUnits"] == 4 and group["duplicates"] == 0
    e = c.fit(v, counts)["result"]["estimates"]
    assert e["columnMargins"] == {"0.0": 4} and len(e["cells"]) == 1
    args = dict(response="x", design=independent)
    wilson = fit(c, v, "wilson", event="0.0", **args)
    assert wilson["events"] == wilson["denominator"] == 4 and wilson["estimate"] == 1
    preview_error(c, v, "wilson", "NUMERIC_LEVEL", event="-0.0", **args)
    preview_error(c, v, "welch", "NUMERIC_LEVEL", **direction)
    choices = dict(direction, contrast=["0.0", "1.0"])
    preview_error(c, v, "welch", "DIRECTION", **choices)
    # A real second group with mean 7. A duplicate visit still fails closed.
    real = zeroes(c, sample + b"5,1,6\n6,1,8\n")
    welch = fit(c, real, "welch", **choices)
    assert welch["groups"]["0.0"]["n"] == 4
    close(welch["estimate"], -13 / 4)
    bad = zeroes(c, sample.replace(b"2,0,", b"1,0,"))
    preview_error(
        c,
        bad,
        "paired",
        "DUPLICATE_VISIT",
        **dict(choices, design=dict(independent, kind="paired", visit="x")),
    )
    # The same spellings are intentional names when the field is text.
    named = zeroes(c, labels, text=True)
    exact = c.fit(named, dict(method=method_id("welch"), floatReview=True, **direction))
    assert "numericLevels" not in c.get("/jobs/" + exact["job"])
    close(exact["result"]["estimates"]["estimate"], -5 / 2)
    assert fit(c, named, "wilson", event="-0.0", **args)["events"] == 2
    # Balanced 2x2 table with both signs in each zero margin. Each cell
    # has five observations. Uniform proportions give OR=1, chi²=0.
    data = b"id,x,y\n"
    for i in range(20):
        tag = "1" if i % 10 >= 5 else ("-0" if i % 2 else "0")
        data += f"{i},{tag},{i // 10}\n".encode()
    table = zeroes(c, data)
    fields = dict(args, group="y")
    fisher = fit(c, table, "fisher", **fields, contrast=["0", "1"], event="0.0", fixedMargins=True)
    close([fisher["estimate"], fisher["p"]], [1, 1])
    chi = fit(c, table, "chi_square", **fields)
    close([chi["df"], chi["p"]], [1, 1])
    assert chi["columnMargins"] == {"0.0": 10, "1.0": 10}


if __name__ == "__main__":
    with lab() as c:
        check(c)
    print(
        "Numeric zero agrees across selection, groups, frequencies, events, pairs, tests and replay. Text labels remain distinct."
    )
