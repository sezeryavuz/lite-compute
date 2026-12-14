"""Model-free CLI and MCP clients for the fixed synthetic Motion example."""

# SPDX-License-Identifier: Apache-2.0
import base64
import json
import os
import secrets
import subprocess
import sys
import time
from pathlib import Path

from motion_client import check_id, digest, raw, recipe, require, schema, verify

version = "2025-11-25"


def operation():
    return secrets.token_hex(16)


class Tools:
    def __init__(self, executable, mode, *, write=False, protocol=version, env=None):
        require(mode in ("cli", "mcp"))
        self.mode = mode
        self.env = env if env is not None else os.environ
        profile = "hosted" if self.env["LITECOMPUTE_URL"].startswith("https://") else "local"
        self.args = [
            str(Path(executable).resolve()),
            "mcp" if mode == "mcp" else "client",
            "--profile",
            profile,
        ]
        if write:
            self.args.append("--write")
        self.seq = 0
        if mode == "mcp":
            self.process = subprocess.Popen(
                self.args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=self.env,
            )
            try:
                answer = self.rpc(
                    "initialize",
                    dict(
                        protocolVersion=protocol,
                        clientInfo=dict(name="motion-example", version="1.0.0"),
                        capabilities={},
                    ),
                )
                require(answer["protocolVersion"] == protocol and "tools" in answer["capabilities"])
                self.rpc("notifications/initialized", {}, notification=True)
                listed = self.rpc("tools/list", {})["tools"]
                self.tools = {item["name"] for item in listed}
                require(
                    len(listed) == len(self.tools)
                    and all(
                        item["inputSchema"]["type"] == item["outputSchema"]["type"] == "object"
                        for item in listed
                    )
                )
                require(("submit" in self.tools) == write and "discover" in self.tools)
            except Exception:
                self.close()
                raise

    def rpc(self, method, params, notification=False):
        request = dict(jsonrpc="2.0", method=method, params=params)
        if not notification:
            self.seq += 1
            request["id"] = self.seq
        self.process.stdin.write(json.dumps(request).encode() + b"\n")
        self.process.stdin.flush()
        if not notification:
            line = self.process.stdout.readline(131074)
            require(
                len(line) <= 131073
                and line.endswith(b"\n")
                and self.env["LITECOMPUTE_TOKEN"].encode() not in line
            )
            answer = json.loads(line)
            require(answer["id"] == self.seq and answer["jsonrpc"] == "2.0")
            return answer["result"]

    def close(self):
        if self.mode == "mcp":
            self.process.stdin.close()
            try:
                require(
                    self.process.wait(timeout=5) == 0
                    and not self.process.stdout.read()
                    and not self.process.stderr.read()
                )
            finally:
                if self.process.poll() is None:
                    self.process.kill()
                    self.process.wait()
                self.process.stderr.close()
                self.process.stdout.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def call(self, name, *, expected=None, **arguments):
        if self.mode == "mcp":
            require(name in self.tools)
            reply = self.rpc("tools/call", dict(name=name, arguments=arguments))
            envelope = reply["structuredContent"]
            require(
                reply["isError"] != envelope["ok"] and json.loads(reply["content"][1]["text"]) == envelope
            )
        else:
            p = subprocess.run(
                [*self.args, name],
                input=json.dumps(arguments).encode(),
                capture_output=True,
                timeout=135,
                env=self.env,
            )
            require(
                not p.stderr
                and len(p.stdout) <= 65536
                and self.env["LITECOMPUTE_TOKEN"].encode() not in p.stdout
            )
            envelope = json.loads(p.stdout)
            require((p.returncode == 0) == envelope["ok"])
        require(envelope["schema"] == "litecompute.client/v1")
        if expected is not None:
            require(not envelope["ok"] and envelope["error"]["code"] == expected)
            return
        if not envelope["ok"]:
            raise ValueError("Request stopped: " + envelope["error"]["code"])
        return envelope["data"]

    def wait(self, job):
        for _ in range(60):
            state = self.call("job", job=check_id(job["id"]))
            if state["state"] == "succeeded":
                return self.call("result", run=check_id(state["run"]))
            require(state["state"] in ("queued", "running"))
            time.sleep(0.2)
        raise TimeoutError("Check the saved job before resubmitting.")


def study(tools):
    call = tools.call
    info = call("discover")
    require(info["api"] == "v1" and info["writeEnabled"] and "csv@1.0.0" in info["readers"])
    (dataset,) = info["client"]["datasets"]
    require(call("datasets")["items"][0]["id"] == dataset)
    body = dict(dataset=dataset, content=base64.b64encode(raw).decode())
    upload = call("upload", **body)
    require(upload["sha256"] == digest(raw) and upload["bytes"] == len(raw))
    u = call("upload", **body, operation=operation(), approval=upload["approval"])
    v = call("validate", draft=u["id"], schema=schema, operation=operation())
    require(v["table"]["quality"]["missing"] == [0, 1] and "sample" not in v["table"])
    fixed = call("freeze", draft=u["id"], dataset=dataset, approval=v["approval"], operation=operation())
    vid = check_id(fixed["id"])
    require(call("versions", dataset=dataset)["items"][0]["id"] == vid)
    t = call("inspect", version=vid)["table"]
    require(t["rows"] == 7 and t["schema"]["columns"] == schema["columns"] and "sample" not in t)
    page = call("methods", version=vid, query="ols1")
    require(any(m["id"] == recipe["method"] and m["available"] for m in page["items"]))
    for name in ("tukey", "games_howell"):
        blocked = name + "@1.0.0"
        methods = call("methods", query=name)["items"]
        require(any(m["id"] == blocked and not m["available"] and m["blocked"] for m in methods))
        call("preview", version=vid, recipe={"method": blocked}, expected="REFERENCE_HOLD")
    call("preview", version=vid, recipe=dict(recipe, missing="stop"), expected="MISSING_REQUIRED")
    preview = call("preview", version=vid, recipe=recipe)
    require(
        preview["population"]["counts"] == dict(total=7, selected=6, used=5)
        and preview["estimate"]["memoryMiB"] > 0
    )
    args = dict(version=vid, recipe=recipe, operation=operation(), approval=preview["approval"])
    first = call("submit", **args)
    require(call("submit", **args)["id"] == first["id"])
    original = tools.wait(first)
    run = original["run"]
    require(call("history", dataset=dataset, kind="runs")["items"][0]["id"] == run)
    points = []
    while len(points) < 5:
        page = call("diagnostics", run=run, offset=len(points), limit=2)
        require(page["sha256"] == original["hashes"]["diagnostics"] and page["items"])
        points.extend(page["items"])
    require(
        [p["residual"] for p in points] == ["0/1"] * 5
        and all("x" not in p and "y" not in p for p in points)
    )
    manifest = call("export", run=run, audience="lab")
    require(manifest["mode"] == "receipt" and [p["label"] for p in manifest["parts"]] == ["result.json"])
    artifact = call(
        "export", run=run, audience="lab", operation=operation(), approval=manifest["approval"]
    )
    require(artifact["artifact"] == "/api/v1/exports/" + check_id(artifact["id"]) + "/bundle")
    review = call("replay", run=run)
    require(review["cache"] is False and review["recipe"] == recipe)
    replay = tools.wait(call("replay", run=run, approval=review["approval"], operation=operation()))
    require(replay["verification"]["state"] == "exact match" and replay["verification"]["cache"] is False)
    return verify(original, replay)


if __name__ == "__main__":
    try:
        with Tools(sys.argv[1], sys.argv[2], write=True) as client:
            print(json.dumps(study(client)))
    except Exception:
        raise SystemExit("Study stopped. Check the scoped grant, connection and saved jobs.") from None
