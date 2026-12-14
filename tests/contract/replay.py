"""Integrity, ordered provenance and cache independence on disposable libraries."""

# SPDX-License-Identifier: Apache-2.0
import copy
import json
import tempfile
from pathlib import Path

from client import Client, lab, service, sha
from comparisons import welch
from motion import raw, recipe, schema
from transform import assay, assay_schema, clean


def encode(value):
    # These mutations touch only strings and integer counts in the exact case.
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def rewrite(bundle, name, edit):
    files = dict(bundle[0])
    item = json.loads(files[name])
    edit(item)
    files[name] = encode(item)
    manifest = json.loads(files["manifest.json"])
    for part in manifest["parts"]:
        if part["label"] == name:
            part.update(sha256=sha(files[name]), bytes=len(files[name]))
    files["manifest.json"] = encode(manifest)
    sums = (
        sha(files["manifest.json"])
        + "  manifest.json\n"
        + "".join(f"{p['sha256']}  {p['label']}\n" for p in manifest["parts"])
    )
    return files, sums


def original():
    with lab() as c:
        d = c.dataset("Motion replay")
        v = c.upload(d, raw, schema)
        r = c.fit(v, recipe)
        b = c.export(r)
        assert c.replay(v, c.export(r, "recipe"))["id"] != r["id"]
        c.replay({"id": "unknown"}, b, bad="INCOMPLETE")
        for name, edit in [
            ("result.json", lambda z: z["estimates"].update(n=999)),
            ("result.json", lambda z: z["hashes"].pop("used")),
            ("recipe.json", lambda z: z["sources"][0].update(inputs=[0])),
            ("recipe.json", lambda z: z["sources"].append(copy.deepcopy(z["sources"][0]))),
            ("manifest.json", lambda z: z["parts"].append(z["parts"][0])),
            ("manifest.json", lambda z: z["parts"][0].update(label="../source.csv")),
            ("manifest.json", lambda z: z["parts"][0].update(bytes=1)),
            ("manifest.json", lambda z: z["parts"].pop()),
            ("manifest.json", lambda z: z["parts"].reverse()),
        ]:
            c.replay(v, rewrite(b, name, edit), bad="CORRUPT")
        inaccessible = rewrite(
            b, "recipe.json", lambda z: z["sources"][0]["rights"].update(originals=False)
        )
        c.replay(v, inaccessible, bad="BLOCKED")
        for edit, reason in [
            (lambda z: z["rights"].update(expires=None), "INVALID_REQUEST"),
            (lambda z: z["rights"].update(expires=253402300800), "BLOCKED"),
            (lambda z: z["rights"].update(basis=" "), "BLOCKED"),
            (lambda z: z["schema"].update(format="csv@no-such-version"), "BLOCKED"),
            (lambda z: z["schema"].update(columns=[]), "BLOCKED"),
        ]:
            changed = rewrite(b, "recipe.json", lambda z: edit(z["sources"][0]))
            c.replay(v, changed, bad=reason)
        for name, content, spec, method, layer in [
            ("bytes", raw.replace(b"\n", b"\r\n"), schema, recipe, "raw"),
            (
                "units",
                raw,
                dict(schema, columns=[schema["columns"][0], dict(schema["columns"][1], unit="cm")]),
                recipe,
                "units",
            ),
            (
                "selection",
                raw,
                schema,
                dict(recipe, where=[dict(recipe["where"][0], bounds=["1", "5"])]),
                "predicate",
            ),
        ]:
            changed = c.fit(c.upload(d, content, spec), method)
            diff = c.get("/runs/" + r["id"] + "/compare?with=" + changed["id"])
            assert diff["first"] == layer, diff["differences"]
            if name == "bytes":
                assert diff["differences"] == ["raw"]
        print(
            "Part labels, counts, graph, estimates, rights, missing sources and ordered differences passed"
        )


def shifted(bundle, delta):
    files, _ = bundle
    label = "diagnostics.jsonl"
    rows = [json.loads(row) for row in files[label].splitlines()]
    rows[-1]["normalQuantile"] += delta
    content = b"".join(encode(row) + b"\n" for row in rows)
    changed = rewrite(bundle, "result.json", lambda z: z["hashes"].update(diagnostics=sha(content)))
    updated, sums = rewrite(
        changed,
        "manifest.json",
        lambda m: next(part for part in m["parts"] if part["label"] == label).update(
            bytes=len(content), sha256=sha(content)
        ),
    )
    updated[label] = content
    return updated, sums


def diagnostic_comparison(c, v, bundle):
    for delta, expected in [(1e-13, "within tolerance"), (1e-5, "different")]:
        updated, sums = shifted(bundle, delta)
        content = updated["diagnostics.jsonl"]
        req = dict(
            manifest=json.loads(updated["manifest.json"]),
            plan=json.loads(updated["recipe.json"]),
            environment=json.loads(updated["environment.json"]),
            reference=json.loads(updated["result.json"]),
            version=v["id"],
            checksums=sums,
        )
        for with_rows in [False, True]:
            if with_rows:
                req["diagnosticDraft"] = c.post("/datasets/" + v["dataset"] + "/drafts", content)["id"]
            _, header = c.call("POST", "/replays/preview", req)
            job = c.post("/replays", req, match=header["ETag"])
            result = c.wait(job)["verification"]
            assert result["state"] == (expected if with_rows else "different"), result
            if with_rows:
                assert result["diagnostics"]["changed"] == 1
                assert result["diagnostics"]["sample"][0]["path"] == "diagnostics/6/normalQuantile"
    print("Isolated all-row comparison and mandatory evidence for nonidentical diagnostics passed")


def derived():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-repeat-") as temp:
        data = Path(temp) / "library"
        with service(data) as (host, code, _):
            c = Client(host, code)
            d = c.dataset("Derived study")
            first = c.upload(d, assay, assay_schema())
            v = c.transform(first, clean)
            r = c.fit(v, welch)
            bundle = c.export(r)
            assert r["result"]["hashes"]["raw"] == sha(assay)
            for edit in [
                lambda z: z.update(inputs=[0, 0]),
                lambda z: z["schema"].update(format="csv"),
                lambda z: z["transform"].update(steps=[]),
                lambda z: z["transform"].update(extra=True),
            ]:
                changed = rewrite(bundle, "recipe.json", lambda z: edit(z["sources"][-1]))
                c.replay(v, changed, bad="CORRUPT")
            # Move both disposable materializations out of reach. No result or
            # stored data in a user's library is touched by this fixture.
            moved = []
            try:
                for w in (first, v):
                    assert w["material"]["id"]
                    obj = data / "objects" / w["material"]["id"]
                    parked = Path(temp) / obj.name
                    obj.rename(parked)
                    moved.append((obj, parked))
                path = "/runs/" + r["id"] + "/replays"
                _, preview = c.call("POST", path + "/preview")
                local = c.wait(c.post(path, match=preview["ETag"]))
                assert local["verification"]["state"] == "exact match"
                assert local["result"]["hashes"] == r["result"]["hashes"]
                fresh = c.replay(v, bundle)
                assert fresh["result"]["hashes"] == r["result"]["hashes"]
            finally:
                for obj, parked in moved:
                    parked.rename(obj)
            diagnostic_comparison(c, v, bundle)
            assert not any((data / "scratch").iterdir())
            assert c.get("/storage")["usage"]["reserved"] == 0
            print("No-cache replay from original bytes and transformation passed")


if __name__ == "__main__":
    original()
    derived()
