# SPDX-License-Identifier: Apache-2.0
import json
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from client import Client, lab, rights

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "tests/science"))
from motion_diagnostics import diagnostics

raw = (root / "web/examples/motion.csv").read_bytes()
recipe = json.loads((root / "testdata/motion.json").read_bytes())
vectors = json.loads((root / "testdata/vectors.json").read_bytes())
schema = dict(
    format="csv@1.0.0",
    columns=[
        dict(id="c1", name="time", type="decimal", unit="s"),
        dict(id="c2", name="distance", type="decimal", unit="m"),
    ],
)


def check(v, r, i):
    assert v["raw"]["sha256"] == vectors["raw"][i]
    result = r["result"]
    assert result["counts"] == {"total": 7, "selected": 6, "used": 5}
    for key in ("selected", "used", "recipe", "typed", "core"):
        assert result["hashes"][key] == (vectors[key][i] if key in ("typed", "core") else vectors[key])
    assert [p["residual"] for p in result["diagnostics"]] == vectors["residuals"][i]
    points, expected = diagnostics(i)
    assert result["diagnostics"] == points
    assert result["hashes"]["diagnostics"] == expected
    assert result["estimates"]["slope"]["unit"] == "m/s"


def main():
    bundles = []
    with lab() as a:
        Client(a.host).get("/datasets", expected=401)
        d = a.dataset("Motion")
        runs = []
        parent = ""
        for i, b in enumerate((raw, raw.replace(b"4,8", b"4,9"))):
            start = time.monotonic()
            v = a.upload(d, b, schema, parent)
            parent = v["id"]
            path = "/versions/" + v["id"]
            missing = a.post(path + "/preview", {**recipe, "missing": "stop"}, expected=422)
            assert missing["error"]["code"] == "MISSING_REQUIRED"
            assert missing["error"]["records"] == [6]
            _, h = a.call("POST", path + "/preview", recipe)
            a.post(path + "/jobs", dict(recipe, missing="stop"), match=h["ETag"], expected=412)
            key = uuid.uuid4().hex

            def submit(_):
                return a.post(path + "/jobs", recipe, match=h["ETag"], key=key, expected=202)

            with ThreadPoolExecutor(20) as pool:
                js = list(pool.map(submit, range(20)))
            assert len({j["id"] for j in js}) == 1
            r = a.wait(js[0])
            print("motion", i + 1, "seconds including retry storm", round(time.monotonic() - start, 3))
            check(v, r, i)
            runs.append(r)
            bundles.append(a.export(r))
        assert a.get("/runs/" + runs[0]["id"] + "/compare?with=" + runs[1]["id"])["sampleEdits"] == [
            {"record": 5, "column": "c2", "before": "8", "after": "9"}
        ]
        full_change = a.get("/runs/" + runs[0]["id"] + "/compare?with=" + runs[1]["id"])
        assert full_change["rowChanges"]["edits"] == [
            {"record": 5, "otherRecord": 5, "column": "c2", "before": "8", "after": "9"}
        ]
        extra = a.dataset("Exact late correction")
        original = raw + b"3,6\n" * 251
        prior = a.fit(a.upload(extra, original, schema), recipe)
        later = a.fit(a.upload(extra, original[:-2] + b"6.000001\n", schema), recipe)
        diff = a.get("/runs/" + prior["id"] + "/compare?with=" + later["id"])
        assert diff["sampleEdits"] == [] and diff["rowChanges"]["changed"] == 1
        assert diff["rowChanges"]["edits"] == [
            dict(record=258, otherRecord=258, column="c2", before="6", after="6.000001")
        ]
        invalid = a.upload(d, raw.replace(b"4,8", b"4,9.0000001"), schema, bad="INVALID_DECIMAL")
        assert invalid["error"]["records"] == [5] and invalid["error"]["column"] == "c2"
        assert len(a.get("/datasets/" + d + "/versions")["items"]) == 2
        const = a.upload(d, b"time,distance\n1,2\n1,3\n1,4", schema)
        assert (
            a.post("/versions/" + const["id"] + "/preview", recipe, expected=422)["error"]["code"]
            == "CONSTANT_X"
        )
        restricted = a.dataset("No rows", dict(rights, originals=False, rows=False))
        rr = a.fit(a.upload(restricted, raw, schema), recipe)
        a.post("/runs/" + rr["id"] + "/exports/preview", dict(mode="full", audience="lab"), expected=403)
        assert not json.loads(a.export(rr, "receipt")[0]["result.json"])["reproducible"]
        a.post("/datasets/" + d + "/revoke")
        a.get("/runs/" + runs[0]["id"], expected=404)
    with lab() as b:
        d = b.dataset("Motion verification")
        for i, (files, sums) in enumerate(bundles):
            start = time.monotonic()
            v = b.upload(d, files["source-01.csv"], schema)
            r = b.replay(v, (files, sums))
            check(v, r, i)
            print("fresh replay", i + 1, round(time.monotonic() - start, 3))
            b.replay(v, (files, sums + "!"), bad="CORRUPT")
            b.replay(v, bundles[1 - i], bad="DIFFERENT")


if __name__ == "__main__":
    main()
