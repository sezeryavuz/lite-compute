# SPDX-License-Identifier: Apache-2.0
"""Check exact ordinal sets, bit boundaries, private reads and persistence."""

import json
import tempfile
import time
from pathlib import Path

from client import Client, rights, service, sha
from domain import col, source
from motion import check, raw, recipe, schema


def sample(c, grant=rights):
    rows = [("other" if i % 4 == 0 else "keep", "" if i % 4 == 1 else str(i)) for i in range(1, 702)]
    v = source(
        c, rows, [col("tag", "text"), col("x", "int64", unit="mm", nulls=[""])], "Ordinal review", grant
    )
    return v, c.fit(
        v,
        dict(
            method="moments@1.0.0",
            response="x",
            floatReview=True,
            missing="available_cases",
            where=[dict(column="tag", op="eq", value="keep")],
        ),
    )


def masks():
    n = range(1, 702)
    return dict(
        selected=[i for i in n if i % 4],
        outside=[i for i in n if not i % 4],
        missing=[i for i in n if i % 4 == 1],
        used=[i for i in n if i % 4 in (2, 3)],
    )


def walk(c, path, expected, total):
    for name, values in expected.items():
        seen = []
        while True:
            p = c.get(path + f"kind={name}&offset={len(seen)}&limit=73")
            assert p["kind"] == name and p["total"] == total and p["count"] == len(values)
            assert p["offset"] == len(seen) and len(p["items"]) <= 73
            seen.extend(p["items"])
            if "nextOffset" not in p:
                break
            assert p["items"] and p["nextOffset"] == len(seen) <= p["count"]
        assert values == seen
        assert c.get(path + f"kind={name}&offset={len(seen)}")["items"] == []


def plane(items, n):
    # Convert a set of powers of two to little-endian bytes.
    return sum(2 ** (i - 1) for i in items).to_bytes((n + 7) // 8, "little")


def reader(c, d, grants):
    auth = c.post("/clients", dict(grants=grants, datasets=[d], expires=int(time.time()) + 600))
    return Client(c.host, bearer=auth["token"])


def main(root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        v = c.upload(c.dataset("Exact"), raw, schema)
        r = c.fit(v, recipe)
        check(v, r, 0)
        walk(
            c,
            "/runs/" + r["id"] + "/membership?",
            dict(outside=[7], missing=[6], selected=list(range(1, 7)), used=list(range(1, 6))),
            7,
        )
        v, r = sample(c)
        path = "/runs/" + r["id"] + "/membership?"
        expected = masks()
        binary = b"".join(plane(expected[k], 701) for k in ("selected", "used"))
        assert r["membership"]["sha256"] == sha(binary) and r["membership"]["bytes"] == 176
        assert c.get("/storage")["usage"]["membership"] == 176
        walk(c, path, expected, 701)
        assert len(c.get(path + "kind=used")["items"]) == 50
        for args in (
            "kind=used&limit=201",
            "kind=used&kind=missing",
            "kind=other",
            "kind=outside&offset=-1",
            "",
        ):
            c.get(path + args, expected=422)
        grants = ["data:read", "run:read"]
        reader(c, v["dataset"], ["run:read"]).get(path + "kind=used", expected=403)
        reader(c, v["dataset"], ["data:read"]).get(path + "kind=used", expected=404)
        walk(reader(c, v["dataset"], grants), path, expected, 701)
        files, _ = c.export(r, "receipt")
        assert b"membership" not in files["result.json"] and r["membership"][
            "id"
        ].encode() not in b"".join(files.values())
        assert "parts" in json.loads(files["manifest.json"])
        limited, private = sample(c, dict(rights, rows=False, originals=False))
        c.post(
            "/clients",
            dict(grants=grants, datasets=[limited["dataset"]], expires=int(time.time()) + 600),
            expected=403,
        )
        reader(c, v["dataset"], grants).get(
            "/runs/" + private["id"] + "/membership?kind=missing", expected=404
        )
        new = c.replay(v, c.export(r))
        assert new["membership"]["id"] != r["membership"]["id"] and new["membership"]["sha256"] == sha(
            binary
        )
    with service(root, False) as (host, code, _):
        c = Client(host, code)
        walk(c, path, expected, 701)
        c.post("/datasets/" + v["dataset"] + "/revoke")
        c.get(path + "kind=used", expected=404)
    print(
        "Exact compatibility, complete 701-row sets, authorization, bounds, replay, restart and withdrawal passed"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-members-") as tmp:
        main(Path(tmp) / "library")
