"""Local container rehearsal. Every Docker resource belongs to this trial."""

# SPDX-License-Identifier: Apache-2.0
import base64
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from service_meter import blocks, controls, disk, group_of, resident, summarize, validate
from study_dispatch import studies
from update_pair import historical_methods

if not __debug__:
    raise SystemExit("Assertions must be enabled")

root = Path(__file__).resolve().parents[2]
prefix = "lite-compute-dev-" + secrets.token_hex(5)
image = sys.argv[1] if len(sys.argv) > 1 else "lite-compute-dev:arm64"
assert image.startswith("lite-compute-dev:")
owner = secrets.token_hex(32)
library = base64.b32encode(secrets.token_bytes(16)).decode().strip("=")
env = dict(
    os.environ,
    PORT="8761",
    LC_OWNER_SHA256=hashlib.sha256(owner.encode()).hexdigest(),
    LC_LIBRARY_ID=library,
    LC_HOST="study.example.test",
    LC_GATEWAY_IP="127.0.0.1",
)
flags = [
    "--read-only",
    "--cap-drop",
    "ALL",
    "--security-opt",
    "no-new-privileges",
    "--user",
    "65532:65532",
    "--cpus",
    "1",
    "--pids-limit",
    "72",
    "--memory",
    "1g",
    "--tmpfs",
    "/tmp:noexec,nosuid,size=64m,mode=1777",
]
settings = [
    name
    for k in ("PORT", "LC_HOST", "LC_LIBRARY_ID", "LC_GATEWAY_IP", "LC_OWNER_SHA256")
    for name in ("-e", k)
]
now = time.monotonic
service = prefix + "-service"
volumes = []
containers = set()
stats = {}
reports = []
folders = []
state = threading.Event()


def emit(message):
    assert owner not in json.dumps(message) and env["LC_OWNER_SHA256"] not in json.dumps(message)
    print(json.dumps(message, separators=(",", ":")), flush=True)


def docker(*args, data=None, ok=True, seconds=300, silent=False):
    p = subprocess.run(
        ["docker", *args], input=data, capture_output=True, text=True, env=env, timeout=seconds
    )
    assert owner not in p.stdout + p.stderr and env["LC_OWNER_SHA256"] not in p.stdout + p.stderr
    if ok is not None and (p.returncode == 0) != ok:
        if not silent:
            print(p.stderr[-1200:], file=sys.stderr)
        raise AssertionError((args[0], p.returncode))
    return p.stdout.strip()


def once(label, *args, mounts=(), network="none", data=None, ok=True, python=False, resource=None):
    name = prefix + "-" + label
    cmd = [
        "run",
        "--pull=never",
        "--name",
        name,
        "--rm",
        "-i",
        "--network",
        network,
        *(resource or flags),
    ]
    if python:
        cmd += ["--entrypoint", "/app/python/bin/python3"]
    for pair in mounts:
        cmd += ["--mount", pair]
    if not python:
        cmd += settings
    containers.add(name)
    out = docker(*cmd, image, *args, data=data, ok=ok)
    if ok:
        containers.discard(name)
    return out


def volume(suffix):
    # A dedicated guest may supply a bounded private test volume. Otherwise
    # each resource is a disposable Docker volume with a unique name.
    base = os.getenv("LC_DISPOSABLE_STORAGE")
    if base:
        folder = Path(base).resolve()
        assert folder.name == prefix.split("-dev-")[0] + "-dev" and (folder / "synthetic-only").is_file()
        path = folder / (prefix + "-" + suffix)
        path.mkdir(mode=0o700)
        if os.getuid() == 0:
            os.chown(path, 65532, 65532)
        folders.append(path)
        return "type=bind,src=" + str(path)
    name = prefix + "-" + suffix
    assert docker("volume", "create", name) == name
    volumes.append(name)
    pair = "type=volume,src=" + name
    once(
        "init-" + suffix,
        "-I",
        "-B",
        "-c",
        "import os;assert os.access('/data',os.W_OK)",
        mounts=[pair + ",dst=/data"],
        python=True,
    )
    return pair


def trial(step, prior=None):
    paths = ["tests", "testdata", "web/examples"]
    mounts = ["type=bind,src=" + str(root / p) + ",dst=/trial/" + p + ",readonly" for p in paths]
    body = json.dumps(dict(code=owner, step=step, prior=prior))
    result = once(
        "client",
        "-B",
        "/trial/tests/performance/host_client.py",
        mounts=mounts,
        data=body,
        network="container:" + service,
        python=True,
    )
    return json.loads(result)


def monitor(pid, folder, cg, container):
    samples = []

    def snapshot():
        stamp = time.monotonic_ns()
        cur = int((cg / "memory.current").read_text())
        peak = int((cg / "memory.peak").read_text())
        cpu = int((cg / "cpu.stat").read_text().split("usage_usec ")[1].split()[0])
        pids = set((cg / "cgroup.procs").read_text().split())
        assert pid in pids and all(child.isdecimal() for child in pids)
        rss = worker = high = 0
        for child in pids:
            proc = Path("/proc") / child
            try:
                current, maximum = resident(proc)
                rss += current
                if child == pid:
                    assert current > 0
                else:
                    worker = max(worker, current)
                    high = max(high, maximum)
            except (FileNotFoundError, ProcessLookupError):
                # A worker can exit between reads. The coordinator must
                # remain alive until the final cgroup sample is recorded.
                if child == pid:
                    raise
        hit = dict(
            rss=rss,
            memory=cur,
            cgroupPeak=peak,
            cpuUs=cpu,
            processes=len(pids),
            worker=worker,
            workerHighWater=high,
        )
        if folder:
            hit.update({key: blocks(folder / key) for key in disk})
        samples.append((stamp, hit))

    snapshot()
    while not state.wait(0.01 if len(samples) < 300 else 0.05):
        snapshot()
    snapshot()
    controls(cg, container)
    # Publish only after measuring through the stop signal. A partial
    # observation can never be accepted as a successful rehearsal.
    return summarize(samples)


def metrics(pid, folder, cg, container):
    try:
        report = monitor(pid, folder, cg, container)
    except (AssertionError, IndexError, KeyError, ArithmeticError, OSError, TypeError, ValueError):
        return
    stats.update(report)


def start(volume, initial=False):
    global listener
    t = now()
    containers.add(service)
    docker(
        "run",
        "--pull=never",
        "-d",
        "--name",
        service,
        "--network",
        "none",
        *flags,
        "--mount",
        volume + ",dst=/data",
        *settings,
        image,
        "serve",
        "--hosted",
        *(["--init"] if initial else []),
    )
    pid = docker("inspect", "-f", "{{.State.Pid}}", service)
    assert pid.isdigit() and int(pid) > 1
    assert docker("inspect", "-f", "{{.HostConfig.NetworkMode}}", service) == "none"
    container = docker("inspect", "-f", "{{.Id}}", service)
    assert len(container) == 64 and set(container) <= set("0123456789abcdef")
    cg = group_of((Path("/proc") / pid / "cgroup").read_text())
    controls(cg, container)
    state.clear()
    stats.clear()
    folder = Path(volume.split("src=")[1]) if "type=bind" in volume else None
    if folder is None and os.getuid() == 0 and "type=volume" in volume:
        name = volume.split("src=")[1]
        assert name.startswith(prefix + "-") and name in volumes
        owned = Path(docker("volume", "inspect", "--format", "{{.Mountpoint}}", name))
        if owned.is_absolute() and owned.is_dir():
            folder = owned
    listener = threading.Thread(target=metrics, args=(pid, folder, cg, container), daemon=True)
    listener.start()
    assert trial("ready")["ready"]
    return round(now() - t, 5)


def stop(crash=False):
    state.set()
    listener.join(4)
    if crash:
        docker("kill", service)
    else:
        docker("stop", "-t", "8", service)
    assert not docker("logs", service)
    assert docker("inspect", "-f", "{{.State.OOMKilled}}", service) == "false"
    docker("rm", service)
    containers.discard(service)
    assert not listener.is_alive(), "Service measurement did not finish"
    report = dict(stats)
    validate(report)
    reports.append(report)
    emit({"resources": report})


def size(volume, *, with_free=False):
    value = once(
        "size",
        "-I",
        "-B",
        "-c",
        "import shutil;from pathlib import Path;print(sum(p.stat().st_size for p in Path('/data').rglob('*') if p.is_file()),shutil.disk_usage('/data').free)",
        mounts=[volume + ",dst=/data,readonly"],
        python=True,
    )
    saved, free = map(int, value.split())
    return (saved, free) if with_free else saved


def upgrade_volume(both, *, same_schema=False):
    stage = now()
    receipt = json.loads(
        once("migrate", "migrate", "--data", "/data", "--out", "/saved/pre-upgrade", mounts=both)
    )
    assert receipt["schema"] == 2
    if same_schema:
        assert receipt == {"applied": False, "schema": 2, "previous": 2}
    if receipt["applied"]:
        assert receipt["previous"] == 1
        assert (
            int(
                once(
                    "verify-upgrade",
                    "verify-backup",
                    "--from",
                    "/saved/pre-upgrade",
                    "--sha256",
                    receipt["snapshot"],
                    mounts=both,
                )
            )
            == receipt["verifiedBytes"]
        )
    emit(
        dict(
            migration={
                "applied": receipt["applied"],
                "seconds": round(now() - stage, 5),
                "verifiedBytes": receipt.get("verifiedBytes", 0),
                **({"retainedSchema": 2} if same_schema else {}),
            }
        )
    )


def run():
    global image
    updated = image
    baseline = os.getenv("LC_PRIOR_IMAGE", updated)
    assert baseline.startswith("lite-compute-dev:")
    historical = historical_methods(baseline, updated)
    image = baseline
    if baseline != updated:
        builds = [
            docker("image", "inspect", "-f", "{{.Id}}", i).removeprefix("sha256:")
            for i in [baseline, updated]
        ]
        assert len(set(builds)) == 2 and all(len(i) == 64 for i in builds)
        emit(dict(images=builds))
    initial = volume("library")
    saved = volume("saved")
    recovered = volume("recovered")

    def bound(v):
        return [v + ",dst=/data"]

    denied = ["serve", "--hosted"]
    once("missing", *denied, "--init", ok=False)
    once("empty", *denied, mounts=bound(initial), ok=False)
    once(
        "unbounded",
        *denied,
        "--init",
        mounts=bound(initial),
        ok=False,
        resource=[x for x in flags if x not in ("--memory", "1g")],
    )
    ready = start(initial, True)
    emit(dict(ready=ready, initialBytes=size(initial)))
    once("locked", *denied, mounts=bound(initial), ok=False)
    study = trial("primary", {"historical": historical})
    items = study["items"]
    emit(
        {
            "studies": studies(items, allow_legacy=baseline != updated),
            "usage": study["storage"]["usage"],
        }
    )
    if os.getenv("LC_HOSTED_FULL") and updated == baseline:
        emit({"boundaries": trial("boundaries")})
        emit({"dimensions": trial("dimensions")})
    emit({"overload": trial("overload", items)})
    spare = trial("spare")
    lost = trial("interrupt", items)
    t = now()
    stop(True)
    start(initial)
    emit({"replacement1": round(now() - t, 5), "recovered": trial("recovered", lost)})
    emit({"verification": trial("verify", items)["readback"]})
    t = now()
    stop()
    both = bound(initial) + [saved + ",dst=/saved"]
    backup = once("snapshot", "backup", "--data", "/data", "--out", "/saved/copy", mounts=both)
    elapsed = now() - t
    assert len(backup) == 64
    backup_size = size(saved)
    env["LC_LIBRARY_ID"] = base64.b32encode(secrets.token_bytes(16)).decode().strip("=")
    once("wrong-id", *denied, mounts=bound(initial), ok=False)
    env["LC_LIBRARY_ID"] = library
    image = updated
    if updated != baseline:
        upgrade_volume(both, same_schema=not historical)
    start(initial)
    emit(
        {
            "replacement2": round(now() - t, 5),
            "backupSeconds": round(elapsed, 5),
            "backupBytes": backup_size,
        }
    )
    emit({"updatedReadback": trial("verify", items)["readback"]})
    if updated != baseline:
        emit({"migrationReplays": trial("migrated", items)})
        # Measure design limits with the candidate solver, never a retired one.
        if os.getenv("LC_HOSTED_FULL"):
            emit({"boundaries": trial("boundaries")})
            emit({"dimensions": trial("dimensions")})
    assert trial("withdraw", spare)["revoked"]
    stop()
    t = now()
    controls = once("controls", "controls", "--data", "/data", "--out", "/saved/controls", mounts=both)
    assert len(controls) == 64
    # Simulate a newer incompatible migration on the disposable copy.
    migration = "import sqlite3; db=sqlite3.connect('/data/catalog.sqlite'); db.execute('PRAGMA user_version=999'); db.close()"
    once("incompatible", "-I", "-B", "-c", migration, mounts=bound(initial), python=True)
    image = baseline
    once("rollback-refusal", *denied, mounts=bound(initial), ok=False)
    once(
        "restore",
        "restore",
        "--data",
        "/data",
        "--from",
        "/saved/copy",
        "--sha256",
        backup,
        "--controls",
        "/saved/controls",
        "--controls-sha256",
        controls,
        mounts=bound(recovered) + [saved + ",dst=/saved,readonly"],
    )
    start(recovered)
    delay = now() - t
    proof = trial("rollback", {"items": items, "spare": spare})
    emit(
        {
            "rollbackSeconds": round(delay, 5),
            "replays": proof["replay"],
            "usage": proof["storage"]["usage"],
        }
    )
    stop()
    assert len(reports) == 4 and all(r["workerHighWater"] > 0 for r in reports)
    emit(
        {
            "status": "verified",
            "executions": len(reports),
            "memoryMeasured": all("cgroupPeak" in r for r in reports),
        }
    )


def cleanup():
    state.set()
    for name in containers:
        assert name.startswith(prefix + "-")
        docker("rm", "-f", name, ok=None)
    for name in volumes:
        assert name.startswith(prefix + "-")
        docker("volume", "rm", name, ok=None)
    for path in folders:
        if path.exists():
            assert path.name.startswith(prefix + "-") and (path.parent / "synthetic-only").exists()
            shutil.rmtree(path)


if __name__ == "__main__":
    try:
        run()
    finally:
        cleanup()
