"""Drive public examples from a separate directory without application imports."""

# SPDX-License-Identifier: Apache-2.0
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(root / "tests/contract"), str(root / "examples")]
from client import Client, service
from motion_client import API, core, raw, recipe, schema
from tools_client import Tools, operation
from transform import assay, assay_schema, clean

grants = (
    "catalog:read data:read data:write run:create run:read run:cancel methods:read export:result".split()
)


def issue(owner, dataset, actions=None, seconds=300, **changes):
    budget = dict(requests=200, jobs=5, uploadBytes=65536, recurring=True)
    if actions is not None:
        budget.update(jobs=0, uploadBytes=0, recurring=False)
    budget.update(changes)
    return owner.post(
        "/clients",
        dict(
            grants=actions or grants,
            datasets=[dataset],
            budget=budget,
            expires=int(time.time()) + seconds,
        ),
        expected=201,
    )


def rss(pid):
    if sys.platform == "darwin":
        return int(subprocess.check_output(["ps", "-p", str(pid), "-o", "rss="]).strip()) * 1024
    return (
        int(
            next(
                x
                for x in Path("/proc", str(pid), "status").read_text().splitlines()
                if x.startswith("VmRSS:")
            ).split()[1]
        )
        * 1024
    )


def stop_job(mode, client, version):
    # Large enough to cancel before publication, with no timing sleep or
    # artificial worker changes. A second cancellation must be harmless.
    if mode == "rest":
        path = "/versions/" + version
        _, tag = client.post(path + "/preview", recipe)
        job, _ = client.post(path + "/jobs", recipe, tag=tag)

        def query(cancel=False):
            path = "/jobs/" + job["id"]
            return client.post(path + "/cancel")[0] if cancel else client.get(path)
    else:
        preview = client.call("preview", version=version, recipe=recipe)
        job = client.call(
            "submit", version=version, recipe=recipe, approval=preview["approval"], operation=operation()
        )

        def query(cancel=False):
            if cancel:
                return client.call("cancel", job=job["id"], operation=operation())
            return client.call("job", job=job["id"])

    assert query(True)["state"] in {"cancelled", "cancelling"}
    for _ in range(60):
        current = query()
        if current["state"] == "cancelled":
            break
        time.sleep(0.1)
    assert (
        current["state"] == "cancelled" and not current.get("run") and query(True)["state"] == "cancelled"
    )


def experiment(owner, exe, environment, folder, server_pid=None):
    files = root / "examples"
    for name in ("motion_client.py", "tools_client.py"):
        shutil.copyfile(files / name, folder / name)
    results = []
    observed = {}
    if server_pid:
        observed["serverBefore"] = rss(server_pid)
    for mode in ("rest", "cli", "mcp"):
        dataset = owner.dataset("Synthetic " + mode)
        item = issue(owner, dataset)
        env = environment(item)
        args = ["motion_client.py"] if mode == "rest" else ["tools_client.py", str(exe), mode]
        start = time.monotonic()
        trial = subprocess.run(
            [sys.executable, "-B", *args], cwd=folder, env=env, capture_output=True, timeout=120
        )
        assert item["token"].encode() not in trial.stdout + trial.stderr
        assert trial.returncode == 0 and not trial.stderr, ("external study", mode, trial.returncode)
        results.append(json.loads(trial.stdout))
        observed[mode + "Ms"] = round((time.monotonic() - start) * 1000)
        assert results[-1]["core"] == core
        run = owner.get("/runs?dataset=" + dataset)["items"][0]["id"]
        source = b"time,distance\n" + b"0,0\n1,2\n2,4\n3,6\n4,8\n" * 8000
        v = owner.upload(dataset, source, schema)
        if mode == "rest":
            api = API(env)
            stop_job(mode, api, v["id"])
        else:
            with Tools(exe, mode, write=True, env=env) as client:
                stop_job(mode, client, v["id"])
                usage = client.call("discover")["client"]["usage"]
                assert usage["jobs"] == 3 and usage["uploadBytes"] == len(raw)
        reader = issue(owner, dataset, ["run:read"])
        with Tools(exe, "mcp" if mode == "rest" else mode, env=environment(reader)) as view:
            result = view.call("result", run=run)
            assert result["reproducible"] is False and "hashes" not in result
            view.call("inspect", version=v["id"], expected="FORBIDDEN")
            view.call("diagnostics", run=run, expected="FORBIDDEN")
            view.call("preview", version=v["id"], recipe=recipe, expected="FORBIDDEN")
            owner.call("DELETE", "/clients/" + reader["client"]["id"])
            view.call("result", run=run, expected="AUTHENTICATION")
        owner.call("DELETE", "/clients/" + item["client"]["id"])
    assert results[0] == results[1] == results[2]
    return observed, dataset, run


def exercise(owner, exe, origin, ca=None, server_pid=None, transport=None):
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-client-") as name:
        folder = Path(name)

        def environment(item):
            env = dict(
                PATH="/usr/bin:/bin", HOME=name, LITECOMPUTE_URL=origin, LITECOMPUTE_TOKEN=item["token"]
            )
            if transport:
                env["LITECOMPUTE_MTLS_DIR"] = str(transport)
            if ca:
                env["SSL_CERT_FILE"] = str(ca)
            return env

        observed, d, run = experiment(owner, exe, environment, folder, server_pid)
        expiring = issue(owner, d, ["run:read"], seconds=2)
        with Tools(exe, "mcp", protocol="2025-06-18", env=environment(expiring)) as client:
            time.sleep(max(0, expiring["client"]["expires"] - time.time() + 0.05))
            client.call("result", run=run, expected="AUTHENTICATION")
        fresh = issue(owner, d, requests=8, jobs=1, uploadBytes=1, recurring=False)
        env = environment(fresh)
        try:
            Tools(exe, "mcp", protocol="1900-01-01", env=env)
        except ValueError:
            pass
        else:
            raise AssertionError("version mismatch")
        if server_pid:
            observed["serverIdle"] = rss(server_pid)
        start = time.monotonic()
        with Tools(exe, "mcp", write=True, env=env) as client:
            observed["initAndListMs"] = round((time.monotonic() - start) * 1000, 1)
            observed["adapterIdle"] = rss(client.process.pid)
            if server_pid:
                observed["serverWithAdapter"] = rss(server_pid)
            assert len(client.tools) == 18
            client.call("result", run=run)
            info = client.call("discover")
            assert info["payableUSD"] == 0 and not info["providers"] and not info["directMCP"]
            assert info["client"]["usage"]["requests"] == 1
            client.call("inspect", version="A" * 26, expected="NOT_FOUND")
            review = client.call("upload", dataset=d, content="YWJj")
            client.call(
                "upload",
                dataset=d,
                content="YWJj",
                approval=review["approval"],
                operation=operation(),
                expected="CLIENT_BUDGET",
            )
            for _ in range(5):
                client.call("history", dataset=d, kind="runs", limit=1)
            client.call("history", dataset=d, kind="runs", expected="CLIENT_BUDGET")
            assert client.call("discover")["client"]["usage"]["requests"] == 8
            observed["adapterActive"] = rss(client.process.pid)
        security(owner, d, exe, environment)
        assert owner.get("/settings/providers")["usage"]["metadata"] == 0
        observed["binaryBytes"] = exe.stat().st_size
        return observed


def security(owner, d, exe, environment):
    now = int(time.time())
    body = dict(grants=grants, datasets=[d], expires=now + 120)
    for budget in (
        None,
        {},
        dict(requests=12, jobs=2, recurring=False, uploadBytes=0),
        dict(requests=12, jobs=1, recurring=True, uploadBytes=-1),
    ):
        owner.post("/clients", dict(body, budget=budget), expected=422)
    version = owner.upload(d, assay, assay_schema())
    allowed = issue(owner, d)
    with Tools(exe, "mcp", write=True, env=environment(allowed)) as client:
        prepare = dict(version=version["id"], transform=dict(steps=clean))
        review = client.call("prepare", **prepare)
        assert review["before"] == 10 and "sample" not in review["table"]
        saved = client.call("prepare", **prepare, operation=operation(), approval=review["approval"])
        assert saved["inputs"] == [version["id"]] and "sample" not in saved["table"]
        assert saved["table"]["typed"] == review["table"]["typed"]
    owner.call("DELETE", "/clients/" + allowed["client"]["id"])
    limited = issue(owner, d, ["run:read"])
    with Tools(exe, "cli", write=True, env=environment(limited)) as client:
        client.call(
            "submit",
            version="A" * 26,
            recipe=recipe,
            approval="0" * 64,
            operation=operation(),
            expected="FORBIDDEN",
        )
    owner.call("DELETE", "/clients/" + limited["client"]["id"])
    with Tools(exe, "cli", env=environment(limited)) as client:
        client.call("discover", expected="AUTHENTICATION")


if __name__ == "__main__":
    exe = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-study-") as tmp:
        with service(Path(tmp) / "library", executable=exe) as (host, code, process):
            result = exercise(Client(host, code), exe, "http://" + host, server_pid=process.pid)
            print(
                "Offline REST, CLI and MCP studies, replay and cancellation passed",
                json.dumps(result, sort_keys=True),
            )
