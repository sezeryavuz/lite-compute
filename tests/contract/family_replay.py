"""Inspect a tiny adjusted tail across transfer and a thousand tied hypotheses."""

# SPDX-License-Identifier: Apache-2.0
import json
import struct
from decimal import Decimal, localcontext

from client import lab, sha
from domain import method_id
from family_probabilities import compare, delta, specs, study
from replay import encode, rewrite
from unit_scale import column, floating


def digest(estimates):
    # These three arrays contain only floats or null, even when a float
    # has an integer spelling in the wire representation.
    bits = dict(estimates)
    for key in ("adjusted", "raw", "logAdjusted"):
        bits[key] = [None if v is None else {"f64": struct.pack(">d", v).hex()} for v in estimates[key]]
    return sha(encode(bits))


def altered(package, index, value):
    def edit(ref):
        e = ref["estimates"]
        h = ref["hashes"]
        assert digest(e) == h["core"] and sha(encode(e)) == h["estimates"]
        e["logAdjusted"][index] = value
        h["estimates"] = sha(encode(e))
        h["core"] = digest(e)

    return rewrite(package, "result.json", edit)


def check_transfer(c):
    v = study(c, "half")
    run = c.fit(v, specs(method_id("bh"), 3))
    assert not compare(run, "bh", "half")
    logged = run["result"]["estimates"]["logAdjusted"][1]
    bundle = c.export(run)
    assert digest(run["result"]["estimates"]) == run["result"]["hashes"]["core"]
    for mode in ("receipt", "recipe"):
        files, _ = c.export(run, mode)
        estimates = json.loads(files["result.json"])["estimates"]
        assert estimates == {"size": 3}
        assert b"logAdjusted" not in files["result.json"] and b"question2" not in files["result.json"]
    for dx, state in [(0.99e-6, "within tolerance"), (-1.01e-6, "different"), (None, "different")]:
        value = None if dx is None else logged + dx
        replay = c.replay(v, altered(bundle, 1, value), expected=state)
        report = replay["verification"]
        assert report["first"] == "core" and report["differences"] == ["core", "estimates"]
        changed = report["estimates"]
        assert changed["changed"] == 1 and changed["failed"] == int(state == "different")
        (sample,) = changed["sample"]
        assert sample["path"] == "estimates/logAdjusted/1"
        assert sample["rule"] == (
            "absolute log probability" if dx is not None else "exact type, shape and definedness"
        )
        assert replay["result"]["hashes"] == run["result"]["hashes"]
    assert c.get("/runs/" + run["id"]) == run
    print("Both compact exports, a direct digest and three log transfer boundaries passed", flush=True)


def tied(c):
    # The largest tied rank determines each of the first 997 results.
    # The last three hypotheses cannot lower that minimum.
    data = [(float(2 * delta),)] * 997 + [(1,)] * 3
    with localcontext() as ctx:
        ctx.prec = 90
        log = float((Decimal(2000) / (997 * 2**1074)).ln())
    table = floating(c, [column("prob")], data)
    recipe = specs(method_id("bh"), 1000)
    result = c.fit(table, dict(recipe, dependence="positive"))
    estimates = result["result"]["estimates"]
    assert estimates["size"] == 1000 and estimates["ids"] == recipe["hypotheses"]
    assert estimates["adjusted"] == [None] * 997 + [1] * 3
    assert estimates["logAdjusted"][-3:] == [None] * 3
    assert max(abs(x - log) for x in estimates["logAdjusted"][:997]) <= 1e-6
    assert len(set(estimates["logAdjusted"][:997])) == 1
    fresh = c.replay(table, c.export(result))
    assert fresh["result"]["hashes"] == result["result"]["hashes"]
    print("997 tied log results and three ordinary probabilities replayed exactly", flush=True)


if __name__ == "__main__":
    with lab() as c:
        check_transfer(c)
        tied(c)
