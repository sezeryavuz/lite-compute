"""Two tiny lower tails at different probabilities used to give one cutoff."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path

from client import Client, service
from domain import close, references
from quantiles import probabilities
from review_record import review_record, review_screen

OLD = "distribution@1.0.2"
CURRENT = "distribution@1.0.3"


def check(root, old, new):
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        v = probabilities(c, [1e-100, 1e-90])
        saved = c.fit(
            v,
            dict(
                method=OLD,
                distribution="t",
                operation="quantile",
                response="target",
                parameters={"df": 0.5},
                floatReview=True,
            ),
        )
        values = saved["result"]["estimates"]["values"]
        assert values[0] == values[1] and values[0] < 0
        bundle = c.export(saved)
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        updated = review_record(c, v, saved, bundle, CURRENT)
        cutoffs = updated["result"]["estimates"]["values"]
        assert cutoffs[0] < cutoffs[1] < 0
        close(cutoffs, references["cutoffHalf"])
    print("Historical Student result preserved, corrected cutoffs distinct, fresh replay verified")


if __name__ == "__main__":
    old, new = [Path(v).resolve(strict=True) for v in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-cutoff-") as tmp:
        root = Path(tmp) / "library"
        check(root, old, new)
        # Keep one historical calculation in the UI library for the first selection.
        ui = Path(tmp) / "browser"
        with service(ui, executable=old) as (host, code, _):
            c = Client(host, code)
            v = probabilities(c, [1e-100, 1e-90])
            c.fit(
                v,
                dict(
                    method=OLD,
                    distribution="t",
                    operation="quantile",
                    response="target",
                    parameters={"df": 0.5},
                    floatReview=True,
                ),
            )
        review_screen(
            ui,
            new,
            OLD,
            CURRENT,
            "Student t cutoffs",
            "Showing 2 of 2",
            design=False,
            cells=("1e-100", "1e-90"),
        )
        print("Historical Student correction reviewed by keyboard at 320 pixels")
