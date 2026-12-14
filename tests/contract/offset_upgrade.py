"""Keep historical rounded scores visible during an explicit, checked recalculation."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
import tempfile
from pathlib import Path

from client import Client, service
from domain import here
from quantiles import probabilities
from review_record import review_record, review_screen

OLD = "distribution@1.0.4"
NEW = "distribution@1.0.5"
scale = 2.0**900
ref = json.loads((here / "normal_offsets.json").read_text())[0]
assert ref["centre"] == -37
target = [scale * delta for delta in ref["offsets"]]
assert target[0] < 0 < target[1] < target[2]


def save(c):
    v = probabilities(c, ref["probabilities"])
    recipe = dict(
        method=OLD,
        response="target",
        floatReview=True,
        distribution="norm",
        operation="quantile",
        parameters=dict(location=str(37 * scale), scale=str(scale)),
        quantileUnit="m",
    )
    earlier = c.fit(v, recipe)
    values = earlier["result"]["estimates"]["values"]
    # These three displacements are all smaller than one ulp at 37.
    assert values != target and len(set(values)) < 3
    return v, earlier, c.export(earlier)


if __name__ == "__main__":
    old, new = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-offsets-") as temp:
        base = Path(temp)
        with service(base / "api", executable=old) as (host, code, _):
            items = save(Client(host, code))
        with service(base / "api", False, executable=new) as (host, code, _):
            current = review_record(Client(host, code), *items, NEW)
            assert current["result"]["estimates"]["values"] == target
            print("Original export unchanged. All three signed displacements and fresh replay verified")
        with service(base / "browser", executable=old) as (host, code, _):
            save(Client(host, code))
        review_screen(
            base / "browser",
            new,
            OLD,
            NEW,
            "sign of a normal cutoff",
            "Showing 3 of 3",
            design=False,
            cells=tuple(map(str, target)),
        )
    print("Keyboard review displayed three distinct normal cutoffs at 320 pixels")
