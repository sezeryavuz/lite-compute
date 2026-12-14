# SPDX-License-Identifier: Apache-2.0
"""Exercise the external reader as a fresh process with no project imports."""

import json
import subprocess
import sys
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from client import Client, rights, service
from motion import raw, recipe, schema, vectors


def read(spec, success=True):
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-client-") as tmp:
        program = Path(tmp) / "reader.py"
        program.write_bytes(Path("examples/receipt_client.py").read_bytes())
        p = subprocess.run(
            [sys.executable, "-I", "-B", str(program)],
            cwd=tmp,
            input=json.dumps(spec),
            text=True,
            capture_output=True,
            env={"HOME": tmp, "PATH": "/usr/bin:/bin"},
            timeout=12,
        )
        assert spec["token"] not in p.stdout + p.stderr
        assert (p.returncode == 0) == success, p.stderr
        if success:
            return json.loads(p.stdout)
        assert p.stdout == "" and p.stderr.startswith("No verified summary.")


def exact_extremes(owner):
    """Check the complete fit, including quantities omitted from the receipt."""
    from fractions import Fraction

    from edge_lines import answers, digest, encode

    expected = answers()
    dataset = owner.dataset("Exact decimal boundaries")
    rights = dict(
        datasets=[dataset],
        expires=int(time.time()) + 120,
        grants=["methods:read", "run:read", "export:result"],
    )
    grant = owner.post("/clients", rights)
    spec = dict(api="v1", port=int(owner.host.split(":")[1]), token=grant["token"])
    for label, case in expected.items():
        x, y = schema["columns"]
        fields = case["metrics"]
        columns = [dict(x, unit=fields["xUnit"]), dict(y, unit=fields["unit"])]
        source = case["source"].encode()
        version = owner.upload(dataset, source, dict(schema, columns=columns))
        assert version["raw"]["sha256"] == digest(source), label
        n = fields["n"]
        counts = dict(total=n, selected=n, used=n)
        run = owner.fit(version, dict(recipe, where=[]))
        replay = owner.replay(version, owner.export(run))
        for item in (run, replay):
            out = item["result"]
            for key, expected_value in (
                ("estimates", fields),
                ("diagnostics", case["diagnostics"]),
                ("counts", counts),
                ("warnings", case["warnings"]),
            ):
                assert encode(out[key]) == encode(expected_value), (label, key)
            for key, reference in (
                ("core", "core"),
                ("typed", "typed"),
                ("selected", "mask"),
                ("used", "mask"),
                ("diagnostics", "detail"),
            ):
                assert out["hashes"][key] == case[reference], (label, key)
        checked = read(dict(spec, original=run["id"], replay=replay["id"]))
        assert checked["sameSummary"] and checked["counts"] == counts
        assert checked["unit"] == checked["comparisonUnit"] == fields["slope"]["unit"]
        assert checked["coreSHA256"] == checked["comparisonSHA256"] == case["core"]
        assert Fraction(checked["slope"]) == Fraction(fields["slope"]["value"])
    owner.call("DELETE", "/clients/" + grant["client"]["id"])
    print(len(expected), "independent decimal lines, diagnostics, exports and fresh replays matched")


def client_test(a):
    d = a.dataset("Local reader")
    v = a.upload(d, raw, schema)
    r = a.fit(v, recipe)
    replay = a.replay(v, a.export(r))
    path = "/runs/" + r["id"]
    grants = ["methods:read", "run:read", "export:result"]
    params = dict(datasets=[d], expires=int(time.time()) + 120, grants=grants)
    delegated = a.post("/clients", params)
    b = Client(a.host, bearer=delegated["token"])
    spec = dict(
        api="v1",
        port=int(a.host.split(":")[1]),
        token=delegated["token"],
        original=r["id"],
        replay=replay["id"],
    )
    summary = read(spec)
    assert summary == dict(
        sameSummary=True,
        slope="2",
        unit="m/s",
        counts=dict(total=7, selected=6, used=5),
        comparisonSlope="2",
        comparisonUnit="m/s",
        coreSHA256=vectors["core"][0],
        comparisonSHA256=vectors["core"][0],
    )
    read(dict(spec, replay=spec["original"]), False)
    read(dict(spec, api="v2"), False)
    read(dict(spec, token=uuid.uuid4().hex), False)
    invalid = ("B" if spec["token"][0] == "A" else "A") + spec["token"][1:]
    read(dict(spec, token=invalid), False)
    assert "diagnostics" not in b.get(path) and "recipe" not in b.get(path)
    b.get(path + "/diagnostics", expected=403)
    b.get("/datasets", expected=403)
    b.get("/settings/providers", expected=403)
    b.get("/versions/" + v["id"], expected=403)
    b.post(path + "/exports/preview", dict(mode="recipe", audience="lab"), expected=403)
    b.post(path + "/exports/preview", dict(mode="full", audience="lab"), expected=403)
    b.post(path + "/exports/preview", dict(mode="receipt", audience="public"), expected=403)
    secret = a.dataset("Separate scope")
    foreign = a.fit(a.upload(secret, raw, schema), recipe)
    b.get("/runs/" + foreign["id"], expected=404)
    assert len(b.get("/runs")["items"]) == len(b.get("/jobs")["items"]) == 2
    assert not b.get("/runs?dataset=" + secret)["items"]
    assert len(b.get("/runs?limit=1&offset=1")["items"]) == 1
    # The same restricted caller can compare two authorized summaries.
    # A different result is a successful comparison, never a replay match.
    corrected = a.upload(d, raw.replace(b"4,8", b"4,9"), schema)
    changed = a.fit(corrected, recipe)
    assert read(dict(spec, replay=changed["id"])) == dict(
        summary, sameSummary=False, comparisonSlope="11/5", comparisonSHA256=vectors["core"][1]
    )
    changed_replay = a.replay(corrected, a.export(changed))
    assert read(dict(spec, original=changed["id"], replay=changed_replay["id"])) == dict(
        summary,
        slope="11/5",
        comparisonSlope="11/5",
        coreSHA256=vectors["core"][1],
        comparisonSHA256=vectors["core"][1],
    )
    # Pure relabelling is a different claim even with an identical numeric digest.
    relabelled = dict(schema, columns=[schema["columns"][0], dict(schema["columns"][1], unit="cm")])
    relabel = a.fit(a.upload(d, raw, relabelled), recipe)
    assert read(dict(spec, replay=relabel["id"])) == dict(
        summary, sameSummary=False, comparisonUnit="cm/s"
    )
    absolute = dict(schema, columns=[schema["columns"][0], dict(schema["columns"][1], unit="K")])
    for body, table, coefficient, unit in [
        (b"time,distance\n0,290\n1,290\n2,290\n", absolute, "0", "deltaK/s"),
        (b"time,distance\n0,0\n1,0\n2,0.000001\n", schema, "1/2000000", "m/s"),
        # The slope and intercept of this line both round to zero.
        (b"time,distance\n0,0\n1,0.000001\n2,0.000001\n", schema, "1/2000000", "m/s"),
        (b"time,distance\n0,4\n1,5\n2,2\n3,5\n4,4\n", schema, "0", "m/s"),
        (b"time,distance\n0,5\n1,1\n2,-1\n", schema, "-3", "m/s"),
    ]:
        sample = a.upload(d, body, table)
        one = a.fit(sample, recipe)
        two = a.replay(sample, a.export(one))
        result = read(dict(spec, original=one["id"], replay=two["id"]))
        assert result["sameSummary"] and result["slope"] == coefficient and result["unit"] == unit
        assert result["coreSHA256"] == result["comparisonSHA256"] == one["result"]["hashes"]["core"]
    read(dict(spec, replay=foreign["id"]), False)
    p = path + "/exports"
    intent = dict(mode="receipt", audience="lab")
    _, h = b.call("POST", p + "/preview", intent)
    key = uuid.uuid4().hex
    with ThreadPoolExecutor(20) as pool:
        ids = list(pool.map(lambda _: b.post(p, intent, match=h["ETag"], key=key)["id"], range(20)))
    assert len(set(ids)) == 1
    summary = b.get("/exports/" + ids[0] + "/bundle", raw=True)
    assert b"result.json" in summary and b"source-" not in summary and b"recipe.json" not in summary
    full = dict(intent, mode="full")
    _, tag = a.call("POST", p + "/preview", full)
    approved = a.post(p, full, match=tag["ETag"])
    b.get("/exports/" + approved["id"] + "/bundle", expected=403)
    b.post(p, dict(mode="full", audience="lab"), match=h["ETag"], key=key, expected=409)
    denied = a.dataset("Result restriction", dict(rights, results=False))
    a.post("/clients", dict(params, datasets=[denied]), expected=403)
    a.post("/datasets/" + d + "/revoke")
    b.get("/exports/" + ids[0] + "/manifest", expected=404)
    b.get("/exports/" + ids[0] + "/bundle", expected=404)
    b.post(p, intent, match=h["ETag"], key=key, expected=410)
    read(spec, False)
    a.call("DELETE", "/clients/" + delegated["client"]["id"])
    b.get(path, expected=401)
    return spec


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-consumer-") as d:
        with service(Path(d) / "library") as (host, code, _):
            owner = Client(host, code)
            req = client_test(owner)
            exact_extremes(owner)
        read(req, False)
    print(
        "Both frozen cores, change, relabelling, constant, rounding, denials and 20 export retries passed"
    )
