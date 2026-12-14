"""Timed, checked REST journeys. Each observation has its own saved library."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "contract"))
import models
import motion
from client import Client, service, sha
from comparisons import close, references, welch
from formats import assay_schema, col
from journey_integrity import observed
from transform import assay, clean

now = time.monotonic
names = ("A", "B", "legacy", "near-limit", "C", "C64")
legacy = json.loads((motion.root / "testdata/legacy.json").read_text())


def study(name):
    if name == "A":
        return motion.raw, motion.schema, motion.recipe
    if name == "B":
        return assay, assay_schema(), welch
    if name.startswith("C"):
        width = 64 if name == "C64" else 4
        data = "".join(models.factorial(width=width)).encode()
        spec = dict(
            format="csv",
            columns=models.schema["columns"]
            + [col(f"pad{k}", "int64", unit="1") for k in range(4, width)],
        )
        return data, spec, models.recipe
    assert name in ("legacy", "near-limit")
    width = 16 if name == "near-limit" else 8
    header = ["field%d" % i for i in range(1, width + 1)]
    spec = dict(
        format="csv@1.0.0",
        columns=[dict(id=f"c{i}", name=k, type="decimal", unit="1") for i, k in enumerate(header, 1)],
    )

    def rows():
        yield ",".join(header) + "\n"
        for i in range(50000):
            values = [i, 2 * i + i % 3] + [i] * (width - 2)
            if width == 16:
                yield ",".join(f"{v:09}.0" if j < 3 else f"{v:09}" for j, v in enumerate(values)) + "\n"
            else:
                yield ",".join(map(str, values)) + "\n"

    data = "".join(rows()).encode()
    if width == 16:
        assert 8200000 < len(data) < 8 * 2**20
    return data, spec, dict(motion.recipe, where=[])


def evaluate(c, name, executable):
    raw, spec, method = study(name)
    start = now()
    v = c.upload(c.dataset("Synthetic " + name), raw, spec)
    if name == "B":
        v = c.transform(v, clean)
    freeze = now()
    path = "/versions/" + v["id"]
    preview, h = c.call("POST", path + "/preview", method)
    budget = preview["estimate"]
    job = c.post(path + "/jobs", method, match=h["ETag"], expected=202)
    r = c.wait(job)
    fit = now()
    result = r["result"]
    e = result["estimates"]
    if name == "A":
        motion.check(v, r, 0)
    elif name == "B":
        assert result["counts"] == dict(total=10, selected=9, used=7)
        assert e["direction"] == "B minus A" and e["unit"] == "mg/L" and e["estimate"] == 2
        close([e["statistic"], e["df"], e["se"], e["p"], *e["interval"]], references["welch"])
    elif name.startswith("C"):
        assert result["counts"] == dict(total=120000, selected=120000, used=120000)
        close([x["estimate"] for x in e["coefficients"]] + [e["r2"]], [10, 2, -3, 13 / 14])
    else:
        assert result["counts"]["used"] == legacy["n"]
        assert result["hashes"]["core"] == legacy["digest"]
    t = now()
    bundle = c.export(r)
    exported = now()
    fresh = c.replay(v, bundle)
    end = now()
    assert result["hashes"] == fresh["result"]["hashes"]
    assert c.get("/storage")["usage"]["scratch"] == 0
    return dict(
        workload=name,
        admission=budget,
        source=sha(raw),
        size=len(raw),
        core=result["hashes"]["core"],
        revision=r["environment"]["build"],
        **observed(name, r, executable),
        seconds={
            k: round(v, 6)
            for k, v in dict(
                freeze=freeze - start,
                fit=fit - freeze,
                answer=fit - start,
                export=exported - t,
                replay=end - exported,
                roundTrip=end - t,
            ).items()
        },
    )


def native(name, profile):
    from sample import Sample, allocated, usage

    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-measure-") as path:
        start = now()
        data = Path(path) / "library"
        with service(data, profile=profile) as (host, code, p):
            ready = now() - start
            c = Client(host, code)
            empty = allocated(data)["total"]
            with Sample(p.pid, data) as s:
                result = evaluate(c, name, sys.argv[1])
            peak = s.peak
            steady = allocated(data)["total"] - empty
        cpu, process = usage()
        result.update(
            profile=profile,
            peak=peak,
            steady=steady,
            empty=empty,
            ready=round(ready, 6),
            free=shutil.disk_usage(path).free,
            processHighWater=process,
            cpuSeconds=cpu,
        )
        return result


def container(name):
    import hosted as h

    # Pin the local image for this whole trial, including its client.
    h.image = h.docker("image", "inspect", "--format", "{{.Id}}", h.image)
    assert h.image.startswith("sha256:") and len(h.image) == 71
    data = h.volume("timed")
    try:
        ready = h.start(data, True)
        empty = h.size(data)
        assert h.docker("inspect", "-f", "{{.Image}}", h.service) == h.image
        result = h.trial("benchmark", name)
        saved, free = h.size(data, with_free=True)
        steady = saved - empty
        h.stop()
        result.update(profile="small", peak=h.reports[-1], steady=steady, empty=empty, ready=ready)
        assert result["peak"].get("processes", 0) > 1
        assert result["peak"]["worker"] > 0 and result["peak"]["workerHighWater"] > 0
        result["free"] = free
        return result
    finally:
        h.cleanup()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("target", help="path to executable or lite-compute-dev:image")
    parser.add_argument("--profile", choices=["small", "laptop"], default="laptop")
    parser.add_argument("--trials", type=int, default=30)
    parser.add_argument("--cases", nargs="+", choices=names, default=names)
    parser.add_argument("--single", choices=names)
    args = parser.parse_args()
    if args.single:
        outcome = (
            container(args.single)
            if args.target.startswith("lite-compute-dev:")
            else native(args.single, args.profile)
        )
        print(json.dumps(outcome, separators=(",", ":")), flush=True)
        return
    assert 0 < args.trials <= 100
    for n in range(args.trials + 1):
        for name in args.cases:
            command = [
                sys.executable,
                "-B",
                __file__,
                args.target,
                "--profile",
                args.profile,
                "--single",
                name,
            ]
            p = subprocess.run(command, capture_output=True, text=True, timeout=420)
            if p.returncode:
                print(json.dumps(dict(trial=n, workload=name, failed=True)), flush=True)
                sys.stderr.write(p.stderr[-1500:])
                sys.exit(1)
            obj = json.loads(p.stdout.splitlines()[-1])
            print(json.dumps(dict(obj, trial=n, warmup=n == 0), separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()
