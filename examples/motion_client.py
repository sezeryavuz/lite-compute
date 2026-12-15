"""Synthetic Motion study using only the Python standard library and REST v1.

Run only with a temporary grant on one authorized synthetic dataset.
Imports the fixed example, submits a job, issues a lab receipt and replays.
"""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import http.client
import json
import os
import re
import secrets
import ssl
import time
from fractions import Fraction
from functools import partial
from urllib.parse import urlsplit

raw = b"time,distance\n0,0\n1,2\n2,4\n3,6\n4,8\n5,\n6,30\n"
schema = dict(
    format="csv@1.0.0",
    columns=[
        dict(id="c1", name="time", type="decimal", unit="s"),
        dict(id="c2", name="distance", type="decimal", unit="m"),
    ],
)
recipe = dict(
    method="ols1@1.0.0",
    x="c1",
    y="c2",
    where=[dict(column="c1", op="between", bounds=["0", "5"], unit="s")],
    missing="complete_pairs",
)
core = "f337ff1d9f71253284c54fa89c1883f594d7cf87eccc105a749fae69845ff424"


def require(ok):
    if not ok:
        raise ValueError("Unexpected response. Stop and review the study.")


def check_id(value):
    require(isinstance(value, str) and re.fullmatch("[A-Z2-7]{26}", value))
    return value


def digest(b):
    return hashlib.sha256(b).hexdigest()


class API:
    def __init__(self, env=None):
        env = env if env is not None else os.environ
        origin = env["LITECOMPUTE_URL"]
        u = urlsplit(origin)
        require(
            u.hostname
            and not u.username
            and not u.password
            and origin == u.scheme + "://" + u.netloc
            and "@" not in u.netloc
        )
        if u.scheme == "https":
            if "LITECOMPUTE_MTLS_DIR" in env:
                from pathlib import Path

                directory = Path(env["LITECOMPUTE_MTLS_DIR"])
                require(directory.is_absolute() and directory.is_dir() and not directory.is_symlink())
                require(not directory.stat().st_mode & 0o077)
                for name in ("client.crt", "server.crt", "client.key"):
                    file = directory / name
                    require(file.is_file() and not file.is_symlink() and not file.stat().st_mode & 0o077)
                context = ssl.create_default_context(cafile=str(directory / "server.crt"))
                context.load_cert_chain(directory / "client.crt", directory / "client.key")
            else:
                context = ssl.create_default_context(cafile=env.get("SSL_CERT_FILE"))
            self.connect = partial(http.client.HTTPSConnection, context=context)
        else:
            require("LITECOMPUTE_MTLS_DIR" not in env)
            require(u.scheme == "http" and u.hostname == "127.0.0.1" and u.port)
            self.connect = http.client.HTTPConnection
        self.host = u.netloc
        self.token = env["LITECOMPUTE_TOKEN"]
        require(re.fullmatch("[A-Z2-7]{52}", self.token))

    def call(self, path, body=None, *, method="GET", tag=None, error=None, binary=False):
        require(path.startswith("/") and not path.startswith("//") and ".." not in path)
        headers = {"Authorization": "Bearer " + self.token}
        if method != "GET":
            headers["Idempotency-Key"] = secrets.token_hex(16)
        if tag:
            require(re.fullmatch('"[a-f0-9]{64}"', tag))
            headers["If-Match"] = tag
        if isinstance(body, bytes):
            headers["X-Content-SHA256"] = digest(body)
        elif body is not None:
            body = json.dumps(body).encode()
            headers["Content-Type"] = "application/json"
        c = self.connect(self.host, timeout=120)
        try:
            c.request(method, "/api/v1" + path, body, headers)
            r = c.getresponse()
            data = r.read(2**20 + 1)
            require(len(data) <= 2**20 and self.token.encode() not in data)
            if error is not None:
                require(400 <= r.status < 500 and json.loads(data)["error"]["code"] == error)
                return None, None
            require(r.status in {200, 201, 202})
            return (data if binary else json.loads(data)), r.getheader("ETag")
        finally:
            c.close()

    def get(self, path):
        return self.call(path)[0]

    def post(self, path, body=None, **kw):
        return self.call(path, body, method="POST", **kw)

    def wait(self, job):
        for _ in range(60):
            state = self.get("/jobs/" + check_id(job["id"]))
            if state["state"] == "succeeded":
                return self.get("/runs/" + check_id(state["run"]))
            require(state["state"] in {"queued", "running"})
            time.sleep(0.2)
        raise TimeoutError("Resume from the saved job ID.")


def verify(first, again):
    # Compute the centred cross product and sum of squares independently.
    points = [
        tuple(map(int, line.split(b",")))
        for line in raw.splitlines()[1:]
        if line.split(b",")[1] and int(line.split(b",")[0]) <= 5
    ]
    x, y = zip(*points, strict=True)
    slope = Fraction(
        len(x) * sum(i * j for i, j in points) - sum(x) * sum(y),
        len(x) * sum(i * i for i in x) - sum(x) ** 2,
    )
    for r in (first, again):
        require(r["counts"] == dict(total=7, selected=6, used=5))
        require(r["exclusions"] == dict(missing=[6], outside=[7]))
        require(r["hashes"]["core"] == core and r["hashes"]["raw"] == digest(raw))
        require(Fraction(r["estimates"]["slope"]["value"]) == slope == 2)
        require(r["estimates"]["slope"]["unit"] == "m/s")
    require(first["hashes"] == again["hashes"])
    return dict(slope="2 m/s", counts=first["counts"], core=core)


def run():
    api = API()
    session = api.get("/session")
    require(session["api"] == "v1" and session["owner"] is False and "csv@1.0.0" in session["readers"])
    grant = session["client"]
    (dataset,) = grant["datasets"]
    require(grant["budget"]["jobs"] - grant["usage"]["jobs"] >= 2)
    source = "/datasets/" + check_id(dataset)
    api.call("/settings/providers", error="FORBIDDEN")
    draft, _ = api.post(source + "/drafts", raw)
    path = "/drafts/" + check_id(draft["id"])
    checked, tag = api.call(path + "/schema", schema, method="PUT")
    require(checked["table"]["quality"]["missing"] == [0, 1] and checked["raw"]["sha256"] == digest(raw))
    v, _ = api.post(source + "/versions", dict(draft=draft["id"]), tag=tag)
    version = check_id(v["id"])
    fit = "/versions/" + version
    require(api.get("/methods/ols1@1.0.0?version=" + version)["available"])
    api.post(fit + "/preview", dict(recipe, method="tukey@1.0.0"), error="REFERENCE_HOLD")
    api.post(fit + "/preview", dict(recipe, missing="stop"), error="MISSING_REQUIRED")
    preview, tag = api.post(fit + "/preview", recipe)
    require(preview["population"]["counts"] == dict(total=7, selected=6, used=5))
    job, _ = api.post(fit + "/jobs", recipe, tag=tag)
    original = api.wait(job)
    path = "/runs/" + check_id(original["id"])
    page = api.get(path + "/diagnostics?view=page&limit=5")
    require(
        [x["residual"] for x in page["items"]] == ["0/1"] * 5
        and page["sha256"] == original["result"]["hashes"]["diagnostics"]
    )
    request = dict(mode="receipt", audience="lab")
    manifest, tag = api.post(path + "/exports/preview", request)
    require(
        manifest["mode"] == "receipt" and [item["label"] for item in manifest["parts"]] == ["result.json"]
    )
    export, _ = api.post(path + "/exports", request, tag=tag)
    receipt, _ = api.call("/exports/" + check_id(export["id"]) + "/parts/result.json", binary=True)
    require(
        digest(receipt) == manifest["parts"][0]["sha256"]
        and json.loads(receipt)["counts"] == original["result"]["counts"]
    )
    review, tag = api.post(path + "/replays/preview")
    require(review["cache"] is False and review["recipe"] == recipe)
    repeat, _ = api.post(path + "/replays", tag=tag)
    replay = api.wait(repeat)
    require(replay["verification"]["state"] == "exact match" and replay["verification"]["cache"] is False)
    return verify(original["result"], replay["result"])


if __name__ == "__main__":
    try:
        print(json.dumps(run()))
    except Exception:
        raise SystemExit("Motion verification stopped. Check the server, grant and saved jobs.") from None
