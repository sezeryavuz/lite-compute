"""A missing Pearson log tail remains a historical result until explicit review."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path

from affine_limits import request, series, verify
from client import Client, service
from domain import method_id, references
from review_record import review_record, review_screen

PREVIOUS = "pearson@1.0.3"


def seed(root, old):
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        v = series(c, 600, 2, 1)
        saved = c.fit(v, dict(request(), method=PREVIOUS))
        pair = saved["result"]["estimates"]["pairs"][0]
        assert pair["p"] is None and "logP" not in pair and "unresolved" in pair["tail"]
        return v, saved, c.export(saved)


def inspect(root, old, new):
    v, saved, export = seed(root, old)
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        updated = review_record(c, v, saved, export, method_id("pearson"))
        old_hashes = saved["result"]["hashes"]
        new_hashes = updated["result"]["hashes"]
        assert {k for k, h in old_hashes.items() if new_hashes[k] != h} == {
            "core",
            "estimates",
            "method",
            "recipe",
        }
        ref = references["rightAngle2"][references["rightAnglePowers"].index(600)]
        verify(updated["result"]["estimates"]["pairs"][0], 2, 600, 1, ref)
        print("Old unresolved Pearson tail and export retained, reviewed replacement verified")


if __name__ == "__main__":
    old, new = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-affine-") as tmp:
        inspect(Path(tmp) / "study", old, new)
        ui = Path(tmp) / "browser"
        seed(ui, old)
        review_screen(
            ui,
            new,
            PREVIOUS,
            method_id("pearson"),
            "a log probability could be missing",
            "log p = -832.4698",
        )
        print("Historical warning and keyboard review at 320 pixels passed")
