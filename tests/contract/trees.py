# SPDX-License-Identifier: Apache-2.0
"""Exercise tree depth and size independently of the surrounding JSON depth."""

from client import lab
from domain import col, source
from quantities import calc, op, ref


def balanced(level):
    if not level:
        return [ref("x")]
    half = balanced(level - 1)
    return [dict(op="add"), *half, *half]


def tests(c):
    v = source(c, [(-2,), (3,)], [col("x", "int64", unit="mm")])
    eight = [dict(op="abs")] * 7 + [ref("x")]
    full = [dict(op="abs"), *balanced(5)]
    assert len(full) == 64
    valid = c.transform(v, [calc("absolute", dict(prefix=eight)), calc("many", dict(prefix=full))])
    assert valid["table"]["sample"] == [["-2", "2", "64"], ["3", "3", "96"]]
    assert valid["table"]["quality"]["evaluations"] == 144
    path = "/versions/" + valid["id"]
    assert c.get(path)["transform"] == valid["transform"]
    r = c.fit(valid, dict(method="moments@1.0.0", floatReview=True, response="many"))
    assert c.replay(valid, c.export(r))["result"]["estimates"] == r["result"]["estimates"]

    # A nested input legal on submission must also fit when wrapped for replay.
    tree = ref("x")
    for _ in range(5):
        tree = op("abs", tree)
    packed = c.transform(v, [calc("absolute", tree)])
    assert packed["transform"]["steps"][0]["expr"] == {"prefix": eight[2:]}
    assert packed["table"]["sample"] == [["-2", "2"], ["3", "3"]]
    for nodes, code in [
        ([dict(op="abs"), *eight], "EXPRESSION_LIMIT"),
        ([dict(op="abs"), *full], "EXPRESSION_LIMIT"),
        ([dict(op="abs")], "RECIPE"),
        ([ref("x"), ref("x")], "RECIPE"),
        ([dict(op="abs", args=[]), ref("x")], "RECIPE"),
        ([dict(op="add"), ref("x")], "RECIPE"),
        ([dict(op="unregistered")], "RECIPE"),
    ]:
        c.transform(v, [calc("bad", dict(prefix=nodes))], error=code)
    # The prefix representation still goes through exact-value safeguards.
    near = source(c, [(2**53,), (2**53 + 1,)], [col("x", "int64", unit="mm")])
    c.transform(near, [calc("a", dict(prefix=eight), True)], error="COLLAPSED_VALUES")
    print(
        "8 vs 9 levels, 64 vs 65 nodes, operand counts, precision, serialization and full replay passed"
    )


if __name__ == "__main__":
    with lab() as c:
        tests(c)
