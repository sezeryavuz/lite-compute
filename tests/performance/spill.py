"""Validate every row of a deterministic source larger than the query buffer."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import http.client
import json
import os
import re
import shutil
import sys
import tempfile
import time
import uuid
from pathlib import Path

from sample import Sample, allocated, usage

project = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(project / "tests/contract"))
from client import Client, service
from formats import col

large = os.getenv("LC_LARGE_DRILL") == "1"
rows, width = (10000000, 40) if large else (1500000, 20)
expected = json.loads(
    (project / "testdata" / ("spill-large.json" if large else "spill.json")).read_text()
)
profile = "large" if large else "laptop"


def emit(**values):
    print(json.dumps(values, separators=(",", ":")), flush=True)


def generate(path):
    h = hashlib.sha256()
    sums = [0] * 100
    fields = [f"{j:012}" for j in range(100000)]
    with path.open("wb") as f:

        def write(b):
            h.update(b)
            f.write(b)

        write((",".join("x%d" % i for i in range(width)) + "\n").encode())
        for i in range(rows):
            key = i % 100
            value = rows - i
            sums[key] += value
            write(
                (
                    f"{key:012},{value:012},"
                    + ",".join(fields[(value + 37 * j) % 100000] for j in range(width - 2))
                    + "\n"
                ).encode()
            )
    size = path.stat().st_size
    assert (3 * 2**30 <= size <= 6 * 2**30) if large else (350 * 2**20 <= size <= 480 * 2**20)
    return h.hexdigest(), sums


def charged():
    """Read only this fresh test container's cgroup, including file cache."""
    group = Path("/sys/fs/cgroup")

    def scalar(name):
        return int((group / ("memory." + name)).read_text())

    def values(name, keys):
        rows = (group / ("memory." + name)).read_text().splitlines()
        items = dict(row.split() for row in rows)
        return {key: int(items[key]) for key in keys.split()}

    quota, period = map(int, (group / "cpu.max").read_text().split())
    return dict(
        cpuQuota=quota,
        cpuPeriod=period,
        affinity=len(os.sched_getaffinity(0)),
        limit=scalar("max"),
        current=scalar("current"),
        peak=scalar("peak"),
        events=values("events", "high max oom oom_kill"),
        memory=values("stat", "anon file file_dirty file_writeback kernel"),
    )


def identity(executable):
    """Read the pinned Go build ID and digest before timing the study."""
    with Path(executable).open("rb") as f:
        header = f.read(8192)
        (revision,) = re.findall(
            rb'(?:Go\x00\x00|Go build ID: ")(?:linux|darwin)-(?:amd64|arm64)-([0-9a-f]{40})(?![0-9a-f])',
            header,
        )
        f.seek(0)
        binary = hashlib.file_digest(f, "sha256").hexdigest()
    return dict(revision=revision.decode("ascii"), binary=binary)


def run():
    container = os.getenv("LC_SPILL_CGROUP") == "1"
    charges = {}
    limit = (8 if large else 1) * 2**30
    build = identity(sys.argv[1]) if os.getenv("LC_SPILL_SERIES") == "1" else {}

    def record(stage):
        if container:
            charges[stage] = charged()

    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-spill-") as tmp:
        free = shutil.disk_usage(tmp).free
        assert free >= (33 if large else 5) * 2**30
        file = Path(tmp) / "stream.csv"
        root = Path(tmp) / "library"
        if container:
            initial = charged()
            cpus = 4 if large else 2
            assert initial["limit"] == limit
            assert initial["cpuPeriod"] > 0 and initial["cpuQuota"] == cpus * initial["cpuPeriod"]
            assert initial["affinity"] >= cpus
            assert len(Path("/proc/swaps").read_text().splitlines()) == 1
        digest, sums = generate(file)
        record("source")
        emit(profile=profile, raw=digest, sourceBytes=file.stat().st_size, free=free, **build)
        cpu = usage()[0]
        elapsed = {}

        def check(start, stage, table):
            elapsed[stage] = time.monotonic() - start
            record(stage)
            actual = {k: table[k] for k in expected[stage]}
            emit(stage=stage, seconds=elapsed[stage], **actual)
            assert actual == expected[stage], stage

        with service(root, profile=profile) as (host, code, proc):
            c = Client(host, code, timeout=680 if large else 160)
            dataset = c.dataset("Synthetic spill")
            with Sample(proc.pid, root) as obs:
                begin = time.monotonic()
                conn = http.client.HTTPConnection(host, timeout=150)
                with file.open("rb") as stream:
                    conn.request(
                        "POST",
                        "/api/v1/datasets/" + dataset + "/drafts",
                        stream,
                        headers={
                            **c.headers,
                            "X-Content-SHA256": digest,
                            "Content-Length": str(file.stat().st_size),
                            "Idempotency-Key": uuid.uuid4().hex,
                        },
                    )
                    res = conn.getresponse()
                    draft = json.loads(res.read())
                    assert res.status == 201 and draft["raw"]["sha256"] == digest, res.status
                conn.close()
                elapsed["upload"] = time.monotonic() - begin
                emit(stage="upload", seconds=elapsed["upload"])
                record("upload")
                file.unlink()
                begin = time.monotonic()
                schema = dict(
                    format="csv", columns=[col("x%d" % i, "int64", unit="1") for i in range(width)]
                )
                u, h = c.call("PUT", "/drafts/" + draft["id"] + "/schema", schema)
                v = c.post("/datasets/" + dataset + "/versions", dict(draft=u["id"]), match=h["ETag"])
                check(begin, "validate", v["table"])
                assert v["table"]["quality"]["bufferMiB"] == (768 if large else 192)
                base = "/versions/" + v["id"]
                recipe = dict(
                    method="linear@1.0.4",
                    response="x3",
                    predictors=["x0", "x2"],
                    floatReview=True,
                    design=dict(
                        kind="independent", unitKey="x1", independent=True, allocation="observation"
                    ),
                )
                t = time.monotonic()
                denial = c.post(base + "/preview", recipe, expected=422)
                assert denial["error"]["code"] == "DESIGN_LIMIT"
                emit(stage="designLimit", code=denial["error"]["code"], seconds=time.monotonic() - t)
                record("designLimit")
                for step in [
                    dict(
                        op="filter",
                        expr=dict(
                            op="eq",
                            args=[dict(column="x0"), dict(literal="49", type="decimal", unit="1")],
                        ),
                    ),
                    dict(
                        op="group",
                        keys=["x0"],
                        floatReview=True,
                        aggregates=[dict(id="total", fn="sum", column="x1")],
                    ),
                    dict(op="sort", keys=["x1"]),
                ]:
                    begin = time.monotonic()
                    r = c.post(base + "/transforms/preview", dict(steps=[step]))
                    check(begin, step["op"], r["table"])
                    if step["op"] == "group":
                        assert all(int(b) == sums[int(a)] for a, b in r["table"]["sample"])
                    elif step["op"] == "sort":
                        assert [int(a[1]) for a in r["table"]["sample"]] == list(range(1, 13))
                    assert not any((root / "scratch").iterdir())
            steady = allocated(root)["total"]
            assert not any((root / "staging").iterdir())
        used, high = usage()
        # Store the observations before checking the ceiling. A failed
        # trial must retain its high-water measurement for inspection.
        record("finish")
        if container:
            obs.peak["cgroupPeak"] = charges["finish"]["peak"]
        emit(
            peak=obs.peak,
            **(dict(charges=charges) if container else {}),
            steady=steady,
            processHighWater=high,
            cpuSeconds=used - cpu,
            seconds=elapsed,
            clean=True,
            withinTarget=max(elapsed.values()) <= (540 if large else 110),
        )
        assert obs.peak["worker"] > 0 and obs.peak["spill"] > 0
        for name, value in charges.items():
            assert value["limit"] == limit
            assert value["events"]["oom"] == value["events"]["oom_kill"] == 0, name
            assert 0 < value["peak"] <= limit, (name, value["peak"])


if __name__ == "__main__":
    run()
