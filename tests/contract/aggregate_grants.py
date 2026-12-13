# SPDX-License-Identifier: Apache-2.0
"""A result grant permits numeric summaries only, including categorical tests."""

import json
import time

from client import Client, lab
from domain import close, col, independent, source


def study(c):
    labels = ["private-first", "private-other"]
    outcomes = ["event-secret", "other-secret"]
    grid = ((11, 22), (33, 14))
    rows = []
    for g, arm in zip(labels, grid, strict=True):
        for event, n in zip(outcomes, arm, strict=True):
            rows.extend([(g, event)] * n)
    cols = [col("id", "id"), col("group", "text"), col("flag", "text")]
    version = source(c, [(i, *row) for i, row in enumerate(rows)], cols)
    r = c.fit(
        version, dict(method="chi_square@1.0.0", response="flag", group="group", design=independent)
    )
    return version, r


def scope(c):
    v, r = study(c)
    grant = c.post(
        "/clients",
        dict(
            grants=["run:read", "export:result"], datasets=[v["dataset"]], expires=int(time.time()) + 120
        ),
    )
    b = Client(c.host, bearer=grant["token"])
    request = "/runs/" + r["id"]
    receipt = b.get(request)
    # For 2 x 2, V equals absolute phi.
    expected = abs(11 * 14 - 33 * 22) / (33 * 47 * 44 * 36) ** 0.5
    close(receipt["estimates"]["cramerV"], expected)
    allowed = {"statistic", "cramerV", "df", "unit", "p", "eligible", "unknown"}
    assert set(receipt["estimates"]) == allowed, set(receipt["estimates"])
    assert receipt["estimates"]["eligible"] == 80 and receipt["estimates"]["unknown"] == 0
    assert not receipt["reproducible"]
    files, _ = b.export(r, "receipt")
    assert set(files) == {"manifest.json", "result.json"} and json.loads(files["result.json"]) == receipt
    for payload in files.values():
        for marker in (
            b"private-",
            b"-secret",
            b"observed",
            b"pearsonResiduals",
            b"standardized",
            b"table",
        ):
            assert marker not in payload
    b.get(request + "/diagnostics", expected=403)
    b.post(request + "/exports/preview", dict(mode="full", audience="lab"), expected=403)
    b.post(request + "/exports/preview", dict(mode="recipe", audience="lab"), expected=403)
    projection = c.export(r, "recipe")
    assert json.loads(projection[0]["result.json"])["estimates"] == receipt["estimates"]
    assert c.replay(v, projection)["verification"]["state"] == "exact match"
    assert c.replay(v, c.export(r))["verification"]["state"] == "exact match"
    print(
        "Cramér V matched absolute phi. Restricted receipts withheld event labels, counts by cell and diagnostics."
    )


if __name__ == "__main__":
    with lab() as c:
        scope(c)
