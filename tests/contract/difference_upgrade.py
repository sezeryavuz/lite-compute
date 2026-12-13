"""The lack of a visible float collision does not guarantee the correct mean."""

# SPDX-License-Identifier: Apache-2.0
import sys
import tempfile
from pathlib import Path

from centres import CONTRAST, FIELDS, RESPONSE, M
from client import Client, service
from comparisons import rows
from domain import independent, method_id, source
from review_record import review_record, review_screen


def earlier(c, name):
    if name == "one":
        v = rows(c, [("B", x) for x in (M, 1, -M)])
        r = dict(RESPONSE, method="one@1.0.2", null="1", nullUnit="1")
        before, after = 0, -2 / 3
    else:
        v = source(
            c, [(i, g, x if g == "B" else i) for i, x in enumerate([M, -M, 3]) for g in "AB"], FIELDS
        )
        r = dict(CONTRAST, method="paired@1.0.1", design=dict(independent, kind="paired", visit="g"))
        before, after = 1 / 3, 0
    run = c.fit(v, dict(r, floatReview=True))
    assert run["result"]["estimates"]["estimate"] == before
    return v, run, c.export(run), after


def study(old, new, tmp):
    root = tmp / "records"
    with service(root, executable=old) as (host, code, _):
        c = Client(host, code)
        saved = {key: earlier(c, key) for key in ("one", "paired")}
    with service(root, False, executable=new) as (host, code, _):
        c = Client(host, code)
        for key, (v, run, package, value) in saved.items():
            fresh = review_record(c, v, run, package, method_id(key))
            assert fresh["result"]["estimates"]["estimate"] == value
            print(key, "old result preserved, new estimate checked and replayed", flush=True)

    root = tmp / "browser"
    with service(root, executable=old) as (host, code, _):
        earlier(Client(host, code), "one")
    review_screen(root, new, "one@1.0.2", method_id("one"), "individual differences", "-0.6666667 1")
    print("One-sample correction confirmed by keyboard in the disposable library")


if __name__ == "__main__":
    old, new = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
    assert old != new
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-difference-") as tmp:
        study(old, new, Path(tmp))
