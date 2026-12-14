"""Check adjusted probabilities against independently ranked binary64 inputs."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import math
import sys
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path

from client import lab
from domain import references
from unit_scale import column, floating

target = (Path(__file__).resolve().parents[2] / "testdata/family-tails.json").read_bytes()
assert (
    hashlib.sha256(target).hexdigest()
    == "3fd58ceb71941248d15fd3bda636b92c58292bb942cbbd97178cfc5195e3dbb8"
)
cases = json.loads(target)
delta = Q(1, 2**1074)


def raw(row):
    return Q(row["units"]) * delta


def study(c, case, reverse=False):
    data = [(float(raw(item)),) for item in cases[case]["raw"]]
    if reverse:
        data.reverse()
    return floating(c, [column("prob")], data)


def specs(method, n, reverse=False):
    ids = ["question" + str(i) for i in range(1, n + 1)]
    if reverse:
        ids.reverse()
    return dict(
        method=method,
        columns=["prob"],
        floatReview=True,
        inputKind="ordinary",
        hypotheses=ids,
        family="Small tail check",
        **({"dependence": "independent"} if method.startswith("bh@") else {}),
    )


def compare(run, key, case, reverse=False):
    expected = cases[case]
    estimates = run["result"]["estimates"]
    ids = run["recipe"]["hypotheses"]
    n = len(expected["raw"])
    assert run["result"]["counts"] == dict(total=n, selected=n, used=n)
    assert estimates["ids"] == ids and estimates["size"] == len(ids) == n
    logs = estimates.get("logAdjusted", [None] * n)
    revised = run["recipe"]["method"] == "bh@1.0.1"
    tiny = revised and any(raw(x) < sys.float_info.min for x in expected[key])
    assert ("logAdjusted" in estimates) == tiny
    assert ("LOG_ADJUSTED" in run["result"]["warnings"]) == tiny
    assert estimates.get("tail") == ("Below normal binary64 range" if tiny else None)
    errors = []
    for j, (observed, prop, log) in enumerate(
        zip(estimates["raw"], estimates["adjusted"], logs, strict=True)
    ):
        i = n - 1 - j if reverse else j
        want = expected[key][i]
        exact = raw(want)
        expected_log = float(want["log"])
        assert Q(observed) == raw(expected["raw"][i]) and 0 < observed <= 1
        if case in ("mixed", "scaled"):
            unit = 500 if case == "mixed" else 100
            label = ("mixed" + ("BH" if key == "bh" else "Holm")) if case == "mixed" else key
            assert float(exact / delta / unit) == references[label][i]
        if revised:
            assert (log is not None) == (prop is None) == (exact < sys.float_info.min)
        if log is not None:
            assert math.isfinite(log) and abs(log - expected_log) <= 1e-6
        if prop is None:
            assert 0 < exact < sys.float_info.min and log is not None
            continue
        assert math.isfinite(prop) and 0 < prop <= 1
        if exact < Q(1, 10**8):
            mismatch = abs(math.log(prop) - expected_log) > 1e-6
        else:
            mismatch = abs(Q(prop) - exact) > Q(1, 10**12) + Q(1, 10**10) * exact
        if mismatch:
            errors.append((key, case, i + 1, math.log(prop), expected_log))
    return errors


def main():
    failures = []
    checks = 0
    with lab() as c:
        methods = {m["id"].split("@")[0]: m["id"] for m in c.get("/methods?limit=200")["items"]}
        for case, expected in cases.items():
            n = len(expected["raw"])
            for reverse in (False, True):
                v = study(c, case, reverse)
                for key in ("holm", "bh"):
                    run = c.fit(v, specs(methods[key], n, reverse))
                    errors = compare(run, key, case, reverse)
                    if errors and not failures:
                        print("First differences", errors, flush=True)
                    failures.extend(errors)
                    checks += n
                    if case == "half" and not errors:
                        archive = c.export(run)
                        assert c.replay(v, archive)["result"]["hashes"] == run["result"]["hashes"]
    print(
        checks,
        "adjustments checked,",
        len(failures),
        "outside tolerance",
        Counter((k, g) for k, g, *_ in failures),
    )
    assert not failures and checks == 140


if __name__ == "__main__":
    main()
