"""Exercise operator selection through startup, recovery and API boundaries."""

# SPDX-License-Identifier: Apache-2.0
import subprocess
import sys
import tempfile
from pathlib import Path

from client import Client, rights, service
from comparisons import welch
from motion import check, raw, recipe, schema
from transform import assay, assay_schema, clean
from validation import interrupt, parsing, submit, wait_for


def rejected(root):
    for args in [
        ["--components="],
        ["--components=columnar"],
        ["--components=core,statistics"],
        ["--components=core,anything"],
        ["--components=core,", "--components=core"],
        ["--components=core", "--components=core,columnar,statistics"],
        ["--components=core", "--methods=welch@1.0.2"],
        ["--methods=welch@1.0.0"],
        ["--methods=welch@1.0.1"],
        ["--methods=tukey@1.0.0"],
        ["--methods=summary@1.0.0,summary@1.0.0"],
        ["--methods=ols1@1.0.0", "--disable=ols1@1.0.0"],
        ["--methods=ols1@1.0.0", "--methods=summary@1.0.0"],
        ["--disable=ols1@1.0.0,"],
        ["--disable=unknown@1.0.0"],
        ["--methods="],
    ]:
        program = str(Path(sys.argv[1]).resolve())
        result = subprocess.run(
            [program, "serve", "--data", str(root), "--port", "0", "--init", *args],
            capture_output=True,
            timeout=8,
            env={"HOME": str(root), "PATH": "/usr/bin:/bin"},
        )
        assert result.returncode == 1 and not root.exists() and not result.stdout, args
    print("15 ambiguous, unsupported or contradictory startup lists refused before initialization")


def file_review(c):
    route = "/providers/zenodo"
    c.post("/settings/providers/zenodo/connect", dict(confirm=True))
    preview = c.post(route + "/previews", dict(operation="lookup", recordId="1"))
    c.headers["X-Confirmation"] = preview["confirmation"]
    item = c.get(route + "/records/1")["record"]
    del c.headers["X-Confirmation"]
    grant = dict(rights, source="Zenodo", version=item["versionDoi"], fetch=True)
    d = c.dataset("Synthetic review", grant)
    review = dict(
        operation="file",
        recordId=item["recordId"],
        dataset=d,
        file=item["files"][0],
        versionDoi=item["versionDoi"],
        metadataDigest=item["metadataDigest"],
    )
    before = c.get("/settings/providers")["usage"]
    assert c.post(route + "/previews", review, expected=422)["error"]["code"] == "READER"
    attempt = dict(review, confirmation="no-authority")
    assert c.post("/datasets/" + d + "/fetches", attempt, expected=422)["error"]["code"] == "READER"
    assert c.get("/settings/providers")["usage"] == before
    assert not c.get("/datasets/" + d + "/drafts")["items"]


def main(root):
    rejected(root)
    with service(root) as (host, code, process):
        c = Client(host, code)
        d = c.dataset("Selected components")
        motion = c.upload(d, raw, schema)
        x = c.upload(d, assay, assay_schema())
        ready = c.transform(x, clean)
        run = c.fit(ready, welch)
        bundle = c.export(run)
        path = "/datasets/" + d + "/drafts"
        earlier = c.post(path, assay)
        _, h = c.call("PUT", "/drafts/" + earlier["id"] + "/schema", assay_schema())
        earlier_match = h["ETag"]
        work = "/versions/" + ready["id"]
        _, review = c.call("POST", work + "/preview", welch)
        heavy = c.post(path, b"x\n" + b"1234567\n" * 290000)
        short = c.post(path, assay)
        active, _ = parsing(c, root, heavy)
        pending, _ = submit(c, short, assay_schema())
        job = c.post(work + "/jobs", welch, match=review["ETag"], expected=202)
        interrupt(c, root, process, active, pending, job)

    with service(root, fresh=False, extra=("--components=core", "--simulate-providers")) as (
        host,
        code,
        _,
    ):
        c = Client(host, code)
        status = c.get("/session")
        assert status["components"] == ["core"]
        assert set(status["methods"]) == {"summary@1.0.0", "ols1@1.0.0"}
        recovery = c.get("/storage")["recovery"]
        assert recovery["queued"] == 2 and recovery["running"] == recovery["scratch"] == 1, recovery
        for draft in (active, pending):
            item, _ = wait_for(c, draft, "failed")
            assert item["validation"]["error"]["code"] == "INTERRUPTED"
        c.wait(job, "INTERRUPTED")
        assert not c.get("/storage")["activity"]["workers"]
        assert c.get("/runs/" + run["id"]) == run and c.export(run) == bundle
        assert (
            c.post("/runs/" + run["id"] + "/replays/preview", expected=422)["error"]["code"] == "BLOCKED"
        )
        c.replay(ready, bundle, bad="BLOCKED")
        assert c.get(work + "/records", expected=422)["error"]["code"] == "READER"
        assert c.post(work + "/preview", welch, expected=422)["error"]["code"] == "METHOD"
        assert c.post(work + "/preview", recipe, expected=422)["error"]["code"] == "METHOD"
        assert (
            c.post(
                "/datasets/" + d + "/versions",
                dict(draft=earlier["id"]),
                match=earlier_match,
                expected=422,
            )["error"]["code"]
            == "READER"
        )
        inspect = "/drafts/" + earlier["id"] + "/inspect"
        for fmt in ("csv", "tsv", "json", "jsonl", "parquet"):
            assert c.post(inspect, dict(format=fmt), expected=422)["error"]["code"] == "READER"
        assert submit(c, pending, assay_schema(), expected=422)[0]["error"]["code"] == "READER"
        c.transform(x, clean, error="READER")
        c.upload(d, assay, assay_schema(), bad="READER")
        file_review(c)
        assert not c.get("/storage")["activity"]["workers"]
        assert not c.get("/storage")["usage"]["reserved"]
        check(motion, c.fit(motion, recipe), 0)

    with service(root, fresh=False, extra=("--components=core,columnar",)) as (host, code, _):
        c = Client(host, code)
        assert len(c.get(work + "/records")["items"]) == 10
        v = c.transform(x, clean)
        assert v["table"]["typed"] == ready["table"]["typed"]
        assert c.post(work + "/preview", welch, expected=422)["error"]["code"] == "METHOD"
        assert c.post(work + "/preview", recipe, expected=422)["error"]["code"] == "METHOD"
        check(motion, c.fit(motion, recipe), 0)

    with service(root, fresh=False, extra=("--methods=summary@1.0.0,welch@1.0.2",)) as (host, code, _):
        c = Client(host, code)
        selected = set(c.get("/session")["methods"])
        assert selected == {"summary@1.0.0", "welch@1.0.2"}
        menu = c.get("/methods?limit=200")["items"]
        assert {m["id"] for m in menu if m["available"]} == selected
        path = "/versions/" + motion["id"] + "/preview"
        assert c.post(path, recipe, expected=422)["error"]["code"] == "METHOD"
        assert c.post(path, welch, expected=422)["error"]["code"] == "METHOD"
        assert c.replay(ready, bundle)["result"]["hashes"] == run["result"]["hashes"]

    with service(root, fresh=False, extra=("--disable=welch@1.0.2",)) as (host, code, _):
        c = Client(host, code)
        assert c.get("/methods/welch@1.0.2")["blocked"] == "Disabled by operator"
        c.replay(ready, bundle, bad="BLOCKED")
        assert c.get("/runs/" + run["id"]) == run
        check(motion, c.fit(motion, recipe), 0)
    print(
        "Core, columnar and statistics admission, transfer refusal, restart and retained results passed"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-components-") as tmp:
        main(Path(tmp) / "library")
