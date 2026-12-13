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
from motion import raw, recipe, schema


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
        sameSummary=True, slope="2", unit="m/s", counts=dict(total=7, selected=6, used=5)
    )
    read(dict(spec, api="v2"), False)
    read(dict(spec, token=uuid.uuid4().hex), False)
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
            req = client_test(Client(host, code))
        read(req, False)
    print("independent receipt comparison, safe errors, twenty export retries and scope isolation passed")
