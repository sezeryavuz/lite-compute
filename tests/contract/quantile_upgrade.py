"""Review two historical off-by-one quantile failures with a second installed build."""

# SPDX-License-Identifier: Apache-2.0
import math
import sys
import tempfile
from pathlib import Path

from client import Client, service
from quantiles import probabilities
from review_record import review_record, review_screen

OLD = "distribution@1.0.1"
CURRENT = "distribution@1.0.5"


def saved(c, family):
    if family == "binom":
        targets = [math.nextafter(0.5, 0), 0.5, math.nextafter(0.5, 1)]
        params = dict(n=999999999, probability=0.5)
        expected = [499999999, 499999999, 500000000]
    else:
        targets = [0.6065306597126334, 0.6065306597126335]
        params = dict(mean=0.5)
        expected = [1, 1]
    v = probabilities(c, targets)
    r = c.fit(
        v,
        dict(
            method=OLD,
            response="target",
            floatReview=True,
            distribution=family,
            operation="quantile",
            parameters=params,
        ),
    )
    previous = r["result"]["estimates"]["values"]
    assert previous != expected, (family, previous)
    return v, r, c.export(r), expected


def inspect(root, old, new):
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        cases = [saved(c, key) for key in ("binom", "pois")]
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        for v, r, package, expected in cases:
            updated = review_record(c, v, r, package, CURRENT)
            assert updated["result"]["estimates"]["values"] == expected
            print(
                r["recipe"]["distribution"],
                r["result"]["estimates"]["values"],
                "preserved, reviewed results",
                expected,
                flush=True,
            )


if __name__ == "__main__":
    old, new = [Path(name).resolve(strict=True) for name in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-quantile-") as tmp:
        inspect(Path(tmp) / "library", old, new)
        ui = Path(tmp) / "browser"
        with service(ui, executable=old) as (host, code, _):
            saved(Client(host, code), "binom")
        review_screen(
            ui,
            new,
            OLD,
            CURRENT,
            "off by a count",
            "Showing 3 of 3",
            design=False,
            cells=("0.49999999999999994", "0.5000000000000001", "499999999", "500000000"),
        )
        print("Keyboard review displayed both adjacent inputs and cutoffs at 320 pixels")
