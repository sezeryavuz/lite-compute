"""Locate residual extremes and flags independently from full diagnostic records."""

# SPDX-License-Identifier: Apache-2.0
import json
import math
import sys
import time
from fractions import Fraction
from pathlib import Path

import models
import motion
from client import Client, lab, sha

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "science"))
import diagnostic_overview as targets


def url(r):
    return "/runs/" + r["id"] + "/diagnostics/overview"


def peak(points, key, direction=max, magnitude=False):
    scores = {}
    for position, row in points:
        if row.get(key) is None:
            continue
        x = row[key]
        y = Fraction(x) if type(x) is str else x
        scores[position] = (abs(y) if magnitude else y, row["record"], x)
    if not scores:
        return None
    score = direction(s[0] for s in scores.values())
    tied = [p for p in scores if scores[p][0] == score]
    first = min(tied)
    return dict(record=scores[first][1], position=first, value=scores[first][2], ties=len(tied))


def read_page(c, run, rows, offset, limit):
    path = "/runs/" + run["id"] + f"/diagnostics?view=page&offset={offset}&limit={limit}"
    got = c.get(path)
    want = dict(
        run=run["id"],
        version=run["version"],
        method=run["recipe"]["method"],
        sha256=run["result"]["hashes"]["diagnostics"],
        offset=offset,
        limit=limit,
        total=len(rows),
        items=rows[offset : offset + limit],
    )
    if offset + limit < len(rows):
        want["nextOffset"] = offset + limit
    if run["recipe"]["method"] in {"ols1@1.0.0", "summary@1.0.0"}:
        # Only exact rationals, integer positions, booleans and ASCII here.
        canonical = json.dumps(want, sort_keys=True, separators=(",", ":")).encode("ascii")
        want["pageSha256"] = sha(canonical)
    else:
        checksum = got.pop("pageSha256")
        assert len(bytes.fromhex(checksum)) == 32
    assert got == want
    assert c.get(path.replace("view=page&", "")) == {"items": want["items"]}


def check_pages(c, run, rows):
    for offset, limit in [(0, 1), (1, 2), (max(0, len(rows) - 1), 40), (len(rows), 200)]:
        read_page(c, run, rows, offset, limit)
    path = "/runs/" + run["id"] + "/diagnostics"
    for query in (
        "view=",
        "view=other",
        "view=page&view=page",
        "offset=0&offset=1",
        "limit=0",
        "limit=201",
        "view=page&record=1",
        "offset=9007199254740992",
        "limit=5&%zz=1",
    ):
        c.get(path + "?" + query, expected=422)


def verify(c, run):
    if run["recipe"]["method"] == "ols1@1.0.0":
        # The exact route doesn't need a separate export part. Read its
        # stored rows by page and restore their canonical JSON lines.
        rows = []
        while len(rows) < run["result"]["counts"]["used"]:
            page = c.get("/runs/" + run["id"] + "/diagnostics?offset=" + str(len(rows)))
            assert page["items"]
            rows.extend(page["items"])
        raw = "".join(json.dumps(p, sort_keys=True, separators=(",", ":")) + "\n" for p in rows).encode()
    else:
        raw = c.export(run)[0]["diagnostics.jsonl"]
        rows = [json.loads(s) for s in raw.splitlines()]
    check_pages(c, run, rows)
    points = list(enumerate(rows, 1))
    count = run["result"]["counts"]["used"]
    assert len(rows) == count
    report = c.get(url(run))
    sections = []
    for start, last in targets.intervals(count):
        chunk = points[start - 1 : last]
        marked = [(i, row["record"]) for i, row in chunk if row["influential"]]
        sections.append(
            dict(
                first=start,
                last=last,
                flagged=len(marked),
                firstFlag=dict(position=marked[0][0], record=marked[0][1]) if marked else None,
                minimum=peak(chunk, "residual", min),
                maximum=peak(chunk, "residual"),
            )
        )
    assert report == dict(
        run=run["id"],
        version=run["version"],
        method=run["recipe"]["method"],
        sha256=sha(raw),
        count=count,
        flagged=sum(row["influential"] for row in rows),
        cookRows=sum(row.get("cook") is not None for row in rows),
        peakResidual=peak(points, "residual", magnitude=True),
        peakLeverage=peak(points, "leverage"),
        peakCook=peak(points, "cook"),
        blocks=sections,
    )
    assert report["sha256"] == run["result"]["hashes"]["diagnostics"]
    assert c.get("/runs/" + run["id"]) == run
    return report


def scoped(c, dataset, run):
    def token(ds, grants):
        return Client(
            c.host,
            bearer=c.post(
                "/clients",
                dict(grants=grants, datasets=[ds], expires=int(time.time()) + 120),
            )["token"],
        )

    full = ["data:read", "run:read"]
    path = url(run)
    pages = [path, path.removesuffix("/overview"), path.removesuffix("/overview") + "?view=page"]
    reader = token(dataset, full)
    clients = [
        Client(c.host),
        token(dataset, ["run:read"]),
        token(dataset, ["data:read"]),
        token(c.dataset("Different scope"), full),
    ]
    for route in pages:
        for client, status in zip(clients, [401, 403, 404, 404], strict=True):
            client.get(route, expected=status)
        assert reader.get(route) == c.get(route)
    for suffix in ("?offset=0", "?limit=1", "?method=unknown"):
        reader.get(path + suffix, expected=422)
    c.post("/datasets/" + dataset + "/revoke")
    for route in pages:
        reader.get(route, expected=404)
        c.get(route, expected=404)


def examples(c):
    for change, (record, value, ties, leverage) in enumerate(targets.motion):
        raw = motion.raw.replace(b"4,8", b"4,9") if change else motion.raw
        v = c.upload(c.dataset("Exact motion"), raw, motion.schema)
        run = c.fit(v, motion.recipe)
        m = verify(c, run)
        assert m["peakResidual"] == dict(position=record, record=record, value=value, ties=ties)
        assert m["peakLeverage"] == dict(position=1, record=1, value=leverage, ties=2)
        assert m["peakCook"] is None and not m["flagged"] and not m["cookRows"]

    data, expected = targets.grouped_pairs()
    d = c.dataset("Two levels")
    v = c.upload(d, data, motion.schema)
    run = c.fit(v, motion.recipe)
    m = verify(c, run)
    assert m["peakResidual"] == dict(position=66, record=68, value="32/1", ties=1)
    assert m["peakLeverage"] == dict(position=1, record=2, value="1/33", ties=len(expected))
    assert m["count"] == 66 and len(m["blocks"]) == 24
    other = c.fit(v, dict(method="summary@1.0.0", y="c1"))
    c.get(url(other), expected=422)
    check_pages(c, other, [])
    scoped(c, d, run)
    print("Exact peaks, gaps, ties, missing Cook distances, scopes and withdrawal checked")


def robust(c):
    # Each predictor cell is observed twice. The fit uses exactly eight
    # observations. Adding noise at one end flags the changed measurement.
    d = c.dataset("Robust intervals")
    for change in (0, 16):
        rows = ["sample,x,z,y"]
        for i in range(8):
            x, z = (-1 if i < 4 else 1), (-1 if i % 4 < 2 else 1)
            rows.append(f"{i + 1},{x},{z},{10 + 2 * x - 3 * z + change * (i == 7)}")
        v = c.upload(d, ("\n".join(rows) + "\n").encode(), models.schema)
        run = c.fit(v, dict(models.recipe, method="hc3@1.0.4"))
        m = verify(c, run)
        assert m["count"] == 8
        if change:
            assert m["cookRows"] == 8 and m["peakCook"]["record"] == 8
            assert m["flagged"] == 1 and m["peakResidual"]["record"] == 8
        else:
            assert m["cookRows"] == 0 and m["peakCook"] is None and m["flagged"] == 0
    print("HC3 with defined and undefined Cook distances checked")


def wide(c):
    # An eligible label can repeat across the entire file. The byte bound,
    # not the requested row limit, determines the end of this page.
    from domain import col, source

    group = "c" * 7200
    count = 176
    version = source(
        c,
        [(group, i) for i in range(count)],
        [col("arm", "text"), col("x", "int64", unit="mm")],
    )
    run = c.fit(
        version,
        dict(
            method="describe@1.0.2",
            response="x",
            group="arm",
            missing="available_cases",
            floatReview=True,
        ),
    )
    path = "/runs/" + run["id"] + "/diagnostics?"
    raw = c.export(run)[0]["diagnostics.jsonl"]
    lines = raw.splitlines(keepends=True)
    assert len(lines) == count and len(raw) > 1 << 20
    error = c.get(path + "limit=200", expected=422)["error"]
    assert error["code"] == "PAGE_LIMIT"
    first = c.get(path + "view=page&limit=200")
    end = first["nextOffset"]
    assert 0 < end == len(first["items"]) < count
    assert sum(map(len, lines[:end])) <= 1 << 20 < sum(map(len, lines[: end + 1]))
    last = c.get(path + "view=page&limit=200&offset=" + str(end))
    assert last["offset"] == end and "nextOffset" not in last
    for page in (first, last):
        assert page["total"] == count and page["limit"] == 200
        assert page["sha256"] == sha(raw) == run["result"]["hashes"]["diagnostics"]
    combined = first["items"] + last["items"]
    assert combined == list(map(json.loads, lines))
    assert combined == [dict(record=i + 1, group=group, value=i, outside=False) for i in range(count)]
    print("Long labels stopped at a complete line and preserved every source record")


def full(c):
    raw = "".join(models.factorial(delta=8)).encode()
    v = c.upload(c.dataset("One late change"), raw, models.schema)
    run = c.fit(v, models.recipe)
    m = verify(c, run)
    assert m["flagged"] == 1 and m["count"] == m["cookRows"] == 120000
    assert m["blocks"][-1]["firstFlag"] == dict(position=120000, record=120000)
    for name, expected in zip(
        ("peakResidual", "peakLeverage", "peakCook"), targets.factorial_end(), strict=True
    ):
        row = m[name]
        assert math.isclose(row["value"], float(expected), rel_tol=1e-10, abs_tol=1e-12)
        if name != "peakLeverage":
            assert row["record"] == row["position"] == 120000 and row["ties"] == 1
    print("All 120,000 diagnostic positions checked, one influential final record")


if __name__ == "__main__":
    with lab() as client:
        examples(client)
        robust(client)
        wide(client)
        full(client)
