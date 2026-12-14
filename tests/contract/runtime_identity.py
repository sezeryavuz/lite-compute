"""Check numerical runtime facts through a saved study and a fresh verification."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path

import motion
from client import Client, service, sha
from comparisons import welch
from replay import encode
from transform import assay, assay_schema, clean

doc = json.loads((Path(__file__).resolve().parents[2] / "web/openapi.json").read_bytes())
families = doc["components"]["schemas"]["BLASTargets"]["x-litecompute-targets"]


def edited(bundle, labels=None, replace_build=False):
    # Change just the chosen environment field. Preserve the original
    # spelling of numbers including tolerances and estimate tails.
    files = dict(bundle[0])
    original = files["environment.json"]
    left, right = original.split(b',"build":', 1)
    if replace_build:
        old = encode(json.loads(original)["build"])
        assert right.startswith(old)
        changed = left + b',"build":"separate-run"' + right[len(old) :]
    else:
        prefix = left.split(b',"blasTargets":', 1)[0]
        changed = prefix + b',"blasTargets":' + encode(labels) + b',"build":' + right
    assert changed != original
    files["environment.json"] = changed
    files["result.json"] = files["result.json"].replace(sha(original).encode(), sha(changed).encode())
    m = json.loads(files["manifest.json"])
    for p in m["parts"]:
        raw = files[p["label"]]
        p.update(bytes=len(raw), sha256=sha(raw))
    files["manifest.json"] = encode(m)
    labels = ["manifest.json", *(p["label"] for p in m["parts"])]
    return files, "".join(sha(files[key]) + "  " + key + "\n" for key in labels)


def preview(c, bundle):
    files, sums = bundle
    return c.post(
        "/replays/inspect",
        dict(
            manifest=json.loads(files["manifest.json"]),
            checksums=sums,
            environment=json.loads(files["environment.json"]),
            plan=json.loads(files["recipe.json"]),
            reference=json.loads(files["result.json"]),
        ),
    )


def only_environment(c, v, r, bundle):
    again = c.replay(v, bundle)
    assert again["result"]["hashes"] == r["result"]["hashes"]
    report = again["verification"]
    assert report["environmentChanged"] is True
    assert report["environmentDigests"] == [
        sha(bundle[0]["environment.json"]),
        sha(c.export(again, "recipe")[0]["environment.json"]),
    ]
    assert report["first"] == "environment" and report["differences"] == ["environment"]


def run(root):
    with service(root) as (host, code, _):
        c = Client(host, code)
        v = c.upload(c.dataset("Runtime check"), assay, assay_schema())
        v = c.transform(v, clean)
        r = c.fit(v, welch)
        assert r["result"]["counts"] == dict(total=10, selected=9, used=7)
        assert r["result"]["estimates"]["estimate"] == 2
        env = r["environment"]
        observe = env["os"] == "linux"
        assert observe == ("blasTargets" in env)
        if observe:
            labels = env["blasTargets"]
            assert len(labels) == 2 and all(label in families[env["arch"]] for label in labels)
            print("Observed Linux numerical targets", *labels)
        exact = c.upload(c.dataset("Motion after Assay"), motion.raw, motion.schema)
        line = c.fit(exact, motion.recipe)
        assert "blasTargets" not in line["environment"]
        assert "blasPending" not in preview(c, c.export(line))
        c.replay(exact, edited(c.export(line), ["Haswell"] * 2), bad="CORRUPT")
        receipt, _ = c.export(r, "receipt")
        assert b"blasTargets" not in receipt["result.json"] and "environment.json" not in receipt
        for mode in ("recipe", "full"):
            bundle = c.export(r, mode)
            review = preview(c, bundle)
            assert not review["environmentChanged"] and review.get("blasPending", False) == observe
            assert json.loads(bundle[0]["environment.json"]) == env
            assert not c.replay(v, bundle)["verification"]["environmentChanged"]
        changed = edited(bundle, replace_build=True)
        assert preview(c, changed)["environmentChanged"]
        only_environment(c, v, r, changed)
        wrong = "Haswell" if env["arch"] == "arm64" else "NeoverseN1"
        for fault in (None, {}, 1, [wrong] * 2, ["Haswell"], ["Haswell"] * 3, ["PrivateTestValue"] * 2):
            c.replay(v, edited(bundle, fault), bad="CORRUPT")
        if observe:
            candidates = (
                ["Haswell", "SkylakeX"] if env["arch"] == "amd64" else ["NeoverseN1", "NeoverseV1"]
            )
            other = next(target for target in candidates if [target] * 2 != env["blasTargets"])
            alternate = edited(bundle, [other] * 2)
            assert (
                not preview(c, alternate)["environmentChanged"] and preview(c, alternate)["blasPending"]
            )
            only_environment(c, v, r, alternate)
            only_environment(c, v, r, edited(bundle, []))
    with service(root, False) as (host, code, _):
        c = Client(host, code)
        path = "/runs/" + r["id"]
        assert c.get(path) == r
        result, h = c.call("POST", path + "/replays/preview")
        assert not result["environmentChanged"] and result.get("blasPending", False) == observe
        replay = c.wait(c.post(path + "/replays", match=h["ETag"]))
        assert replay["verification"]["state"] == "exact match"
        assert replay["verification"]["environmentChanged"] is False
        assert "environmentDigests" not in replay["verification"]
        diff = c.get(path + "/compare?with=" + replay["id"])
        assert not diff["differences"] and ("blasTargets" in diff) == observe
        if observe:
            assert diff["blasTargets"] == [labels, labels]
        print("Environment-only changes, seven invalid reports, restart and exact replay checked")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-observation-") as folder:
        run(Path(folder) / "library")
