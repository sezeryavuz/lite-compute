"""Two-build check of the endpoint flag in a full-size rank matrix."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path

from client import Client, service
from rank_order import inspect, study
from review_record import review_record, review_screen

retired = "spearman@1.0.0"
replacement = "spearman@1.0.1"
n = 1_000_000


def archived(root, old):
    with service(root, profile="large", executable=old) as (host, code, _):
        c = Client(host, code, timeout=480)
        v, saved = study(c, n, retired)
        pairs = saved["result"]["estimates"]["pairs"]
        assert len(pairs) == 6
        assert all(not p.get("roundedToBoundary") and "differentRanks" not in p for p in pairs)
        return v, saved, c.export(saved)


def check(root, old, new):
    version, saved, export = archived(root, old)
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code, timeout=480)
        updated = review_record(c, version, saved, export, replacement)
        inspect(updated, n)
        assert (
            sum(pair.get("roundedToBoundary", False) for pair in updated["result"]["estimates"]["pairs"])
            == 5
        )
        assert saved["result"]["hashes"]["diagnostics"] == updated["result"]["hashes"]["diagnostics"]
        assert saved["result"]["hashes"]["method"] != updated["result"]["hashes"]["method"]
    print(
        "Original export preserved, old replay blocked, million-row rank diagnostics unchanged",
        flush=True,
    )


def browser(root, old, new):
    # Select the retired entry with only that run present.
    with service(root, profile="large", executable=old) as (host, code, _):
        study(Client(host, code, timeout=480), n, retired)
    review_screen(
        root,
        new,
        retired,
        replacement,
        "An imperfect ordering",
        "Ranks that differ",
        design=False,
        cells=(
            "Rounded to 1 · imperfect association",
            "Rounded to -1 · imperfect association",
            "reversed",
            "as observed",
        ),
    )


if __name__ == "__main__":
    old, new = [Path(value).resolve(strict=True) for value in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-rank-history-") as folder:
        check(Path(folder) / "transfer", old, new)
        browser(Path(folder) / "review", old, new)
        print("Both signs of rounded rank correlations labelled after explicit keyboard review")
