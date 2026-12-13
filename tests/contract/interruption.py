# SPDX-License-Identifier: Apache-2.0
"""Terminate only a disposable child at a known boundary. Reopen with the stock build."""

import hashlib
import http.client
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import closing
from pathlib import Path

from client import Client, rights, service
from motion import check, raw, recipe, schema
from transform import assay, assay_schema, clean
from validation import wait_for

files = "staged written synced closed renamed object-dir staging-dir".split()


def stages(point):
    return [point + "." + s for s in ["write", "commit", "visible"]]


cases = {
    "dataset": stages("intent") + stages("dataset"),
    "draft": files + stages("draft") + ["object.raw", "link.raw"],
    "validate": stages("cleared") + files + ["object.material", "link.material"] + stages("validated"),
    "review": stages("review-queued")
    + stages("review-running")
    + files
    + ["object.material", "link.material"]
    + stages("review-succeeded"),
    "reject": stages("review-failed"),
    "version": ["version.write", "object.raw", "link.raw", "object.material", "link.material"]
    + stages("frozen"),
    "derive": files
    + ["next." + point for point in files]
    + stages("version")
    + ["version.parent", "object.membership", "link.membership", "object.material", "link.material"],
    "analysis": stages("job")
    + ["job.parent"]
    + stages("running")
    + files
    + ["run.write", "run.parent", "object.detail", "link.detail"]
    + stages("succeeded"),
    "members": ["next." + point for point in files]
    + ["object.membership", "link.membership", "succeeded.commit", "succeeded.visible"],
    "export": stages("export") + ["export.parent"],
    "withdraw": stages("withdrawn"),
    "delete": ["removed-records"] + stages("removed") + ["removed-files"],
}


def seed(directory):
    with service(directory) as (host, code, _):
        c = Client(host, code)
        motion = c.upload(c.dataset("Motion"), raw, schema)
        run = c.fit(motion, recipe)
        check(motion, run, 0)
        a = c.upload(c.dataset("Assay"), assay, assay_schema())
        table = c.transform(a, clean)
        draft = c.post("/datasets/" + a["dataset"] + "/drafts", assay)
        u, h = c.call("PUT", "/drafts/" + draft["id"] + "/schema", assay_schema())
        assert u["table"]["typed"] == a["table"]["typed"]
        return dict(motion=motion, run=run, assay=a, draft=u, tag=h["ETag"], derived=table)


def prepare(c, s, action):
    case = s["assay"]
    base = "/datasets/" + case["dataset"]
    if action == "dataset":
        return "POST", "/datasets", dict(title="Second", rights=rights), None
    if action == "draft":
        return "POST", base + "/drafts", assay, None
    if action in ("review", "reject"):
        c.headers["Prefer"] = "respond-async"
        spec = assay_schema()
        if action == "reject":
            spec = dict(spec, columns=spec["columns"][:1])
        return "PUT", "/drafts/" + s["draft"]["id"] + "/schema", spec, None
    if action == "validate":
        return "PUT", "/drafts/" + s["draft"]["id"] + "/schema", assay_schema(), None
    if action == "version":
        return "POST", base + "/versions", dict(parent=case["id"], draft=s["draft"]["id"]), s["tag"]
    if action == "withdraw":
        return "POST", base + "/revoke", None, None
    if action == "delete":
        review, h = c.call("GET", base + "/deletion-preview")
        return (
            "DELETE",
            base,
            dict(confirmation="delete dataset and dependent records", revision=review["revision"]),
            h["ETag"],
        )
    if action == "derive":
        target, body = "/versions/" + case["id"] + "/transforms", dict(steps=clean)
        preview = target + "/preview"
    elif action == "members":
        path = "/versions/" + s["derived"]["id"]
        target, body = (
            path + "/jobs",
            dict(method="moments@1.0.0", response="level", missing="available_cases", floatReview=True),
        )
        preview = path + "/preview"
    elif action == "export":
        target, body = "/runs/" + s["run"]["id"] + "/exports", dict(mode="full", audience="lab")
        preview = target + "/preview"
    else:
        assert action == "analysis"
        target, body = "/versions/" + s["motion"]["id"] + "/jobs", recipe
        preview = "/versions/" + s["motion"]["id"] + "/preview"
    _, h = c.call("POST", preview, body)
    return "POST", target, body, h["ETag"]


def interrupt(binary, directory, prepared, action, point, key):
    env = {"HOME": str(directory), "PATH": "/usr/bin:/bin", "LC_TRIAL_BOUNDARY": point}
    args = [str(binary), "serve", "--data", str(directory), "--port", "0"]
    with subprocess.Popen(args, env=env, stdout=subprocess.PIPE, text=True) as child:
        try:
            endpoint = child.stdout.readline()
            assert endpoint.startswith("Open http://127.0.0.1:")
            c = Client(endpoint.split("//")[1].strip().rstrip("/"), child.stdout.readline().split()[-1])
            request = prepare(c, prepared, action)
            try:
                response, _ = c.call(*request, key=key)
                # A background worker can reach its cut after the 202 response.
                assert action in ("analysis", "members", "review", "reject") and response["id"]
            except (http.client.RemoteDisconnected, ConnectionError, http.client.IncompleteRead):
                pass
            result = child.wait(20)
            assert result == -signal.SIGKILL, result
            return request
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(8)


def audit(directory):
    with closing(sqlite3.connect((directory / "catalog.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        # Independently reconcile catalogue pointers, role links and on-disk bytes.
        objects = {}
        for rid, role, oid, sha, length in db.execute(
            "SELECT record,role,id,sha,bytes FROM parts JOIN objects ON id=object"
        ):
            data = (directory / "objects" / oid).read_bytes()
            assert len(data) == length and hashlib.sha256(data).hexdigest() == sha
            objects[rid, role] = dict(id=oid, sha256=sha, bytes=length)
        records = {}
        for rid, kind, data in db.execute("SELECT id,kind,doc FROM records"):
            row = json.loads(data)
            records[rid] = row
            assert row["id"] == rid
            for name in ("raw", "material", "detail", "membership"):
                if row.get(name, {}).get("id"):
                    assert objects.pop((rid, name)) == row[name]
            if kind == "version":
                assert row["table"]["typed"] and row["table"]["rows"] > 0
        assert not objects
        for rid, kind in db.execute("SELECT id,kind FROM records WHERE kind IN ('run','job')"):
            row = records[rid]
            if kind == "job":
                assert (row["state"] == "succeeded") == bool(row.get("run"))
                if row.get("run"):
                    assert records[row["run"]]["job"] == rid
            else:
                assert records[row["job"]]["run"] == rid
        assert not any((directory / "scratch").iterdir())
        assert not any((directory / "staging").iterdir())
        return records


def check_staging(client, directory, point):
    folder = directory / "staging"
    files = list(folder.iterdir())
    if point.removeprefix("next.") not in ("staged", "written", "synced", "closed"):
        assert not files
        return
    (partial,) = files
    assert partial.name.startswith("interrupted-") and partial.is_file()
    status = client.get("/storage")
    assert status["recovery"]["staged"] == 1
    assert status["usage"]["staging"] == partial.stat().st_size
    preview = client.post("/storage/cleanup/preview")
    assert "interrupted" not in preview["classes"]
    assert partial.is_file()
    # Advance just this disposable file's age, never the machine clock.
    n = partial.stat().st_size
    os.utime(partial, (1, 1))
    preview, h = client.call("POST", "/storage/cleanup/preview")
    # Background policy expiry may win after the grace period.
    if "interrupted" in preview["classes"]:
        assert preview["classes"]["interrupted"] == dict(count=1, bytes=n)
        try:
            client.post("/storage/cleanup", dict(revision=preview["revision"]), match=h["ETag"])
        except AssertionError as err:
            if "STALE_PREVIEW" not in str(err):
                raise
    assert not partial.exists()


def inspect(c, s, action, point, request, key):
    # Previous committed runs have to stay readable through every restart.
    v = s["motion"]
    check(v, c.get("/runs/" + s["run"]["id"]), 0)
    assert c.get("/storage")["healthy"]
    if action == "members":
        job = c.call(*request, key=key, expected=202)[0]
        if point == "succeeded.visible":
            run = c.wait(job)
            assert run["membership"]["bytes"] == 4
            assert c.get("/runs/" + run["id"] + "/membership?kind=missing")["items"] == [4, 9]
        else:
            assert not c.wait(job, "INTERRUPTED").get("run")
        assert len(c.get("/runs")["items"]) == 1 + (point == "succeeded.visible")
        return
    if action == "analysis":
        completed = point in ("job.visible", "running.write", "running.commit", "succeeded.visible")
        submitted = point not in ("job.write", "job.parent", "job.commit")
        jobs = c.get("/jobs")["items"]
        assert len(jobs) == 1 + submitted
        if submitted:
            job = c.call(*request, key=key, expected=202)[0]
            if completed:
                check(v, c.wait(job), 0)
            else:
                final = c.wait(job, "INTERRUPTED")
                assert not final.get("run")
        else:
            c.call(*request, key=key, expected=409)
        assert len(c.get("/runs")["items"]) == 1 + completed
        return
    if action == "dataset":
        assert len(c.get("/datasets")["items"]) == 2 + (point == "dataset.visible")
        expected = 201 if point in ("intent.write", "intent.commit", "dataset.visible") else 409
        c.call(*request, key=key, expected=expected)
        assert len(c.get("/datasets")["items"]) == 2 + (expected == 201)
        return
    if action == "export":
        if point == "export.visible":
            out = c.call(*request, key=key, expected=201)[0]
            assert c.get("/exports/" + out["id"] + "/manifest") == out["manifest"]
        else:
            c.call(*request, key=key, expected=409)
        return
    d = s["assay"]["dataset"]
    path = "/datasets/" + d + "/versions"
    if action in ("delete", "withdraw"):
        gone = point in ("removed.visible", "removed-files", "withdrawn.visible")
        for original in (s["assay"], s["derived"]):
            c.get("/versions/" + original["id"], expected=404 if gone else 200)
        c.get(path, expected=404 if gone else 200)
        return
    expanded = point in ("version.visible", "frozen.visible")
    versions = c.get(path)["items"]
    assert len(versions) == 2 + expanded
    if action in ("review", "reject"):
        c.headers["Prefer"] = "respond-async"
        if point in ("review-queued.write", "review-queued.commit"):
            c.call(*request, key=key, expected=409)
            assert c.get("/drafts/" + s["draft"]["id"]) == s["draft"]
            return
        reply, h = c.call(*request, key=key, expected=202)
        assert h["Idempotency-Replayed"] == "true"
        complete = point in (
            "review-queued.visible",
            "review-running.write",
            "review-running.commit",
            "review-succeeded.visible",
        )
        row, _ = wait_for(c, reply, "succeeded" if complete else "failed")
        if complete:
            assert row["table"] == s["draft"]["table"]
            assert row["material"]["id"] != s["draft"]["material"]["id"]
        else:
            assert not row.get("table") and not row["material"]["id"]
            assert (row["validation"]["error"]["code"] == "INTERRUPTED") == (
                point != "review-failed.visible"
            )
        return
    if action == "validate":
        row = c.get("/drafts/" + s["draft"]["id"])
        if point in ("cleared.write", "cleared.commit"):
            assert row == s["draft"]
        elif point == "validated.visible":
            assert row["table"] == s["draft"]["table"]
            assert row["material"]["id"] != s["draft"]["material"]["id"]
        else:
            assert not row.get("table") and not row["material"]["id"]
        return
    if expanded or point == "draft.visible":
        obj, headers = c.call(*request, key=key, expected=201)
        assert headers["Idempotency-Replayed"] == "true"
        if expanded:
            assert obj in versions
            assert obj["table"] == s["derived" if action == "derive" else "assay"]["table"]
        else:
            assert c.get("/drafts/" + obj["id"]) == obj
    else:
        c.call(*request, key=key, expected=409)
    if action == "version":
        c.get("/drafts/" + s["draft"]["id"], expected=404 if expanded else 200)


def main():
    production, alternate = map(lambda v: Path(v).resolve(strict=True), sys.argv[1:3])
    assert alternate != production and alternate.name.startswith("lite-compute-dev-cuts-")
    assert b"LC_TRIAL_BOUNDARY" not in production.read_bytes()
    count = 0
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-restart-") as workspace:
        baseline = Path(workspace) / "seed"
        sample = seed(baseline)
        audit(baseline)
        for action, points in cases.items():
            if len(sys.argv) > 3 and action not in sys.argv[3:]:
                continue
            start = time.monotonic()
            for point in points:
                try:
                    with tempfile.TemporaryDirectory(dir=workspace) as trial:
                        directory = shutil.copytree(baseline, Path(trial) / "library")
                        key = uuid.uuid4().hex
                        request = interrupt(alternate, directory, sample, action, point, key)
                        with service(directory, fresh=False, executable=production) as (host, code, _):
                            c = Client(host, code)
                            inspect(c, sample, action, point, request, key)
                            check_staging(c, directory, point)
                        records = audit(directory)
                        if action == "draft":
                            assert sum(
                                "raw" in r and "created" not in r for r in records.values()
                            ) == 1 + (point == "draft.visible")
                        if action == "delete" and point in ("removed.visible", "removed-files"):
                            assert not any(
                                record.get("dataset") == sample["assay"]["dataset"]
                                for record in records.values()
                            )
                        count += 1
                except Exception as err:
                    raise AssertionError((action, point)) from err
            print(
                action,
                len(points),
                "abrupt exits and verified restarts",
                round(time.monotonic() - start, 3),
                "seconds",
                flush=True,
            )
    assert count
    print(count, "checked process-interruption points")


if __name__ == "__main__":
    main()
