# SPDX-License-Identifier: Apache-2.0
"""Recompute source-code versions independently and test a change to each layer."""

import json
from pathlib import Path

from client import lab, sha
from comparisons import welch
from replay import encode, rewrite
from transform import assay, assay_schema, clean


def digest(item):
    return sha(encode(item))


def versions():
    base = Path(__file__).resolve().parents[2]
    root = base / "workers"

    def stage(names):
        files = {name + ".py": sha((root / (name + ".py")).read_bytes()) for name in names.split()}
        files["runtime.lock.json"] = sha((base / "packaging/runtime.lock.json").read_bytes())
        return digest(files)

    read = "common main parquet_guard precision readers units"
    return dict(
        parser=stage(read + " data_worker inspection"),
        transform=stage(read + " data_worker expressions grouping provenance reductions transforms"),
        analysis=stage(
            "centering common data_worker discrete inference linear main normal_cutoff options population precision readers reductions row_io scaled statistics_worker student tails tallies units"
        ),
    )


def compare(c, v, modified, first):
    parts, sums = modified
    req = dict(
        manifest=json.loads(parts["manifest.json"]),
        plan=json.loads(parts["recipe.json"]),
        environment=json.loads(parts["environment.json"]),
        reference=json.loads(parts["result.json"]),
        version=v["id"],
        checksums=sums,
    )
    _, header = c.call("POST", "/replays/preview", req)
    result = c.wait(c.post("/replays", req, match=header["ETag"]))["verification"]
    assert result["state"] == "different" and result["first"] == first, result


def main(c):
    known = versions()
    first = c.upload(c.dataset("Implementation inspection"), assay, assay_schema())
    v = c.transform(first, clean)
    r = c.fit(v, welch)
    assert first["table"]["quality"]["implementation"] == known["parser"]
    assert v["table"]["quality"]["implementation"] == known["transform"]
    assert r["environment"]["implementations"] == known
    assert c.get("/methods/" + welch["method"])["implementation"] == known["analysis"]
    bundle = c.export(r)
    refs = json.loads(bundle[0]["recipe.json"])["sources"]
    for i, layer in enumerate(("parser", "transform")):
        pin = known[layer]
        assert refs[i]["implementation"] == pin
        newpin = sha((layer + " alternative").encode())
        modified = rewrite(bundle, "recipe.json", lambda z: z["sources"][i].update(implementation=newpin))
        c.replay(v, modified, bad="CORRUPT")
        if not i:
            expected = digest([["csv", newpin]])
        else:
            s = refs[1]
            expected = digest([[[0], s["transform"], digest(s["schema"]), s["typed"], newpin]])
        altered = rewrite(modified, "result.json", lambda z: z["hashes"].update({layer: expected}))
        compare(c, v, altered, layer)
    changed = sha(b"analysis alternative")
    # Preserve canonical exponent spelling in the untouched tolerance policy.
    parts = dict(bundle[0])
    target = "environment.json"
    parts[target] = parts[target].replace(known["analysis"].encode(), changed.encode())
    modified = rewrite(
        (parts, ""),
        "manifest.json",
        lambda z: next(p for p in z["parts"] if p["label"] == target).update(sha256=sha(parts[target])),
    )

    def adjust(z):
        z["environment"] = sha(modified[0]["environment.json"])
        z["hashes"]["method"] = digest(dict(method=welch["method"], implementation=changed))

    compare(c, v, rewrite(modified, "result.json", adjust), "method")
    assert c.replay(v, bundle)["result"]["hashes"] == r["result"]["hashes"]
    state = c.get("/storage")
    assert state["methodMismatches"] == 1 and state["replayDifferences"] == 3
    assert state["activity"]["replayRefusals"] == 2
    assert {"REPLAY_DIFFERENCE", "REPLAY_REFUSED"} <= set(state["alerts"])
    print("Parser, preparation and numerical source hashes, integrity and first changes verified")


if __name__ == "__main__":
    with lab() as c:
        main(c)
