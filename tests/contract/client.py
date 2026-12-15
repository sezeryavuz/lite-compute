# SPDX-License-Identifier: Apache-2.0
"""Disposable REST client. Works without any application or database imports."""

import contextlib
import hashlib
import http.client
import json
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

rights = dict(
    creator="LiteCompute contributors",
    citation="Synthetic motion study",
    retrieved="2026-12-13",
    version="1",
    persistentId="",
    source="Local",
    license="CC0-1.0",
    basis="Synthetic example",
    audience="lab",
    expires=0,
    fetch=False,
    process=True,
    retain=True,
    metadata=True,
    results=True,
    rows=True,
    originals=True,
    confirmed=True,
)


def sha(b):
    return hashlib.sha256(b).hexdigest()


class Client:
    def __init__(self, host, code=None, bearer=None, timeout=160, context=None):
        self.context = context
        self.timeout = timeout
        self.host = host
        self.headers = {"Origin": ("https://" if context else "http://") + host}
        if bearer:
            self.headers["Authorization"] = "Bearer " + bearer
        if code:
            session, h = self.call("POST", "/session", {"code": code})
            self.headers["Cookie"] = h["Set-Cookie"].split(";")[0]
            self.headers["X-CSRF-Token"] = session["csrf"]

    def call(self, method, path, value=None, match=None, expected=None, key=None, raw=False):
        if getattr(self, "context", None):
            c = http.client.HTTPSConnection(self.host, timeout=self.timeout, context=self.context)
        else:
            c = http.client.HTTPConnection(self.host, timeout=self.timeout)
        headers = {**self.headers, "Idempotency-Key": key or uuid.uuid4().hex}
        if match:
            headers["If-Match"] = match
        if isinstance(value, bytes):
            headers["X-Content-SHA256"] = sha(value)
        elif value is not None:
            headers["Content-Type"] = "application/json"
            value = json.dumps(value).encode()
        c.request(method, "/api/v1" + path, value, headers)
        resp = c.getresponse()
        b = resp.read()
        c.close()
        ok = resp.status == expected if expected else 200 <= resp.status < 300
        if not ok:
            code = json.loads(b)["error"]["code"] if b.startswith(b'{"error"') else "unexpected"
            raise AssertionError((method, path.split("/")[1], expected, resp.status, code))
        return (b if raw or not b else json.loads(b)), resp.headers

    def get(self, path, **opts):
        return self.call("GET", path, **opts)[0]

    def post(self, path, body=None, **opts):
        return self.call("POST", path, body, **opts)[0]

    def dataset(self, title, grant=rights):
        return self.post("/datasets", {"title": title, "rights": grant}, expected=201)["id"]

    def upload(self, d, b, schema, parent="", bad=None):
        u = self.post(f"/datasets/{d}/drafts", b, expected=201)
        expected = 413 if bad == "FIELD_SIZE" else 422 if bad else 200
        u, h = self.call("PUT", "/drafts/" + u["id"] + "/schema", schema, expected=expected)
        if bad:
            assert u["error"]["code"] == bad
            return u
        return self.post(
            f"/datasets/{d}/versions", dict(draft=u["id"], parent=parent), match=h["ETag"], expected=201
        )

    def wait(self, job, error=None):
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            state = self.get("/jobs/" + job["id"])
            if state["state"] == "succeeded":
                assert not error
                return self.get("/runs/" + state["run"])
            if state["state"] in ("failed", "cancelled"):
                assert error and state["error"]["code"] == error, state.get("error")
                return state
            time.sleep(0.01)
        raise TimeoutError("job")

    def transform(self, v, steps, right="", error=None):
        path = "/versions/" + v["id"] + "/transforms"
        body = dict(steps=steps, right=right)
        preview, h = self.call("POST", path + "/preview", body, expected=422 if error else 200)
        if error:
            assert preview["error"]["code"] == error, preview["error"]
            return
        return self.post(path, body, match=h["ETag"], expected=201)

    def fit(self, v, recipe, error=None):
        path = "/versions/" + v["id"]
        _, h = self.call("POST", path + "/preview", recipe)
        job = self.post(path + "/jobs", recipe, match=h["ETag"], expected=202)
        return self.wait(job, error)

    def export(self, r, mode="full"):
        path = "/runs/" + r["id"] + "/exports"
        body = dict(mode=mode, audience="lab")
        m, h = self.call("POST", path + "/preview", body)
        ex = self.post(path, body, match=h["ETag"], expected=201)
        base = "/exports/" + ex["id"]
        raw = self.get(base + "/manifest", raw=True)
        assert m == json.loads(raw)
        files = {"manifest.json": raw}
        for part in m["parts"]:
            label = part["label"]
            b = self.get(base + "/parts/" + label, raw=True)
            assert len(b) == part["bytes"] and sha(b) == part["sha256"]
            files[label] = b
        sums = self.get(base + "/parts/checksums.sha256", raw=True).decode()
        assert sums == "".join(f"{sha(data)}  {label}\n" for label, data in files.items())
        return files, sums

    def replay(self, v, bundle, bad=None, *, expected="exact match"):
        files, sums = bundle
        req = {"version": v["id"], "checksums": sums}
        for k, name in zip(
            ["manifest", "plan", "reference", "environment"],
            ["manifest", "recipe", "result", "environment"],
        ):
            req[k] = json.loads(files[name + ".json"])
        preview, h = self.call("POST", "/replays/preview", req, expected=422 if bad else 200)
        if bad:
            assert preview["error"]["code"] == bad
            return
        job = self.post("/replays", req, match=h["ETag"], expected=202)
        r = self.wait(job)
        assert r["verification"]["state"] == expected, r["verification"]
        assert r["verification"]["cache"] is False
        return r


@contextlib.contextmanager
def service(root, fresh=True, profile="small", extra=(), executable=None):
    binary = str(Path(executable or sys.argv[1]).resolve())
    args = [binary, "serve", "--data", str(root), "--port", "0"]
    if fresh:
        args += ["--init", "--profile", profile]
    args.extend(extra)
    with subprocess.Popen(
        args, stdout=subprocess.PIPE, text=True, env={"HOME": str(root), "PATH": "/usr/bin:/bin"}
    ) as p:
        try:
            first = p.stdout.readline().strip()
            assert first.startswith("Open http://"), "unable to start"
            host = first.split("//")[1].rstrip("/")
            code = p.stdout.readline().split()[-1]
            yield host, code, p
        finally:
            if p.poll() is None:
                p.terminate()
            p.wait(8)


@contextlib.contextmanager
def lab():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-") as d:
        with service(Path(d) / "library") as (host, code, _):
            yield Client(host, code)
