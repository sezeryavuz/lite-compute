"""Exercise a disposable Linux test volume at the small profile's physical reserve."""

# SPDX-License-Identifier: Apache-2.0
import http.client
import json
import os
import subprocess
import sys
import tempfile
from contextlib import closing, contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "contract"))
from client import Client, service, sha
from migration import check as check_schema
from migration import initial
from motion import check, raw, recipe, schema
from upgrade import admin

mib = 1 << 20
reserve = 512 * mib
block = 4096
disk = Path("/pressure")
binary = "/app/litecompute"


def check_mount():
    # Require an empty, separately mounted volume, explicit disposable
    # marker and an isolated, non-root container. Never fill host scratch.
    if not __debug__ or sys.platform != "linux" or os.environ.get("LC_ISOLATED_VM") != "1":
        raise SystemExit("A dedicated disposable Linux volume is required")
    assert os.geteuid() == 65532 and disk.is_mount() and disk.resolve() == disk
    info = Path("/proc/self/mountinfo").read_text().splitlines()
    mounts = [v for v in info if v.split()[4] == str(disk)]
    assert len(mounts) == 1 and " - ext4 " in mounts[0]
    assert disk.stat().st_uid == os.geteuid() and disk.stat().st_mode & 0o077 == 0
    assert not any(p.is_symlink() for p in disk.iterdir())
    assert sorted(p.name for p in disk.iterdir()) == ["synthetic-only"]
    assert (disk / "synthetic-only").read_bytes() == b"lite-compute-dev disposable reserve trial\n"
    assert sorted(p.name for p in Path("/sys/class/net").iterdir()) == ["lo"]
    v = os.statvfs(disk)
    assert v.f_frsize == v.f_bsize == block
    assert 3072 * mib <= v.f_bavail * block <= v.f_blocks * block <= 4096 * mib


def free():
    return os.statvfs(disk).f_bavail * block


@contextmanager
def remaining(folder, target):
    assert reserve - block <= target <= 600 * mib and target % block == 0
    with tempfile.TemporaryFile(dir=folder) as pad:
        deficit = free() - target
        assert 0 < deficit < 3584 * mib
        os.posix_fallocate(pad.fileno(), 0, deficit)
        for _ in range(10):
            os.fsync(pad.fileno())
            diff = free() - target
            if not diff:
                break
            size = os.fstat(pad.fileno()).st_size
            assert abs(diff) <= 8 * mib
            if diff < 0:
                os.ftruncate(pad.fileno(), size + diff)
            else:
                os.posix_fallocate(pad.fileno(), size, diff)
        assert free() == target, (free(), target)
        yield


def probe(host, url):
    with closing(http.client.HTTPConnection(host, timeout=6)) as conn:
        conn.request("GET", url)
        response = conn.getresponse()
        response.read()
        return response.status


def emit(**fields):
    print(json.dumps(fields, sort_keys=True, separators=(",", ":")), flush=True)


def frozen(c, r):
    base = "/runs/" + r["id"] + "/exports"
    choice = dict(mode="receipt", audience="lab")
    _, headers = c.call("POST", base + "/preview", choice)
    export = c.post(base, choice, match=headers["ETag"])
    url = "/exports/" + export["id"] + "/bundle"
    return url, sha(c.get(url, raw=True))


def administration(root, lib, limits, run):
    # Copying into an alias of a source must leave both trees intact.
    alias = root / "path"
    alias.symlink_to(lib / "objects")
    for action in ("backup", "controls"):
        child = alias / ("nested-" + action)
        admin(binary, root, action, "--data", lib, "--out", child, ok=False)
        assert not child.exists()

    snapshot, control = root / "copy", root / "controls"
    index = admin(binary, root, "backup", "--data", lib, "--out", snapshot)
    assert index == sha((snapshot / "index.json").read_bytes())
    guard = admin(binary, root, "controls", "--data", lib, "--out", control)
    assert guard == sha(control.read_bytes())
    args = ["--from", snapshot, "--sha256", index, "--controls", control, "--controls-sha256", guard]
    nested = root / "copy-link"
    nested.symlink_to(snapshot / "objects")
    admin(binary, root, "restore", "--data", nested / "restore", *args, ok=False)
    assert not (nested / "restore").exists()
    admin(binary, root, "verify-backup", *args[:4])
    emit(aliasesRefused=3, verified=True)
    old = root / "old"
    initial(old, limits)
    check_schema(old, 1)
    prior = sha((old / "catalog.sqlite").read_bytes())
    restore, migration = root / "restored", root / "before-change"
    migrate = ["migrate", "--data", old, "--out", migration]
    for action, path, call in (
        ("restore", restore, ["restore", "--data", restore, *args]),
        ("migrate", migration, migrate),
    ):
        with remaining(root, reserve):
            admin(binary, root, *call, ok=False)
            emit(operation=action, refused=True, created=path.exists(), free=free())
            assert not path.exists() and free() == reserve
    check_schema(old, 1)
    assert prior == sha((old / "catalog.sqlite").read_bytes())
    changed = json.loads(admin(binary, root, *migrate))
    assert changed["applied"] and changed["snapshot"] == sha((migration / "index.json").read_bytes())
    check_schema(old, 2)
    admin(binary, root, "restore", "--data", restore, *args)
    with service(restore, False, executable=binary) as (host, code, _):
        c = Client(host, code)
        assert c.get("/storage")["limits"] == limits
        assert c.get("/runs/" + run["id"]) == run
    emit(migration=True, restore=True, original=True)


def study(root):
    lib = root / "library"
    initial = free()
    with service(lib, executable=binary) as (host, code, _):
        c = Client(host, code)
        limits = c.get("/storage")["limits"]
        assert limits["reserve"] == reserve
        d = c.dataset("Saved")
        v = c.upload(d, raw, schema)
        r = c.fit(v, recipe)
        package = c.export(r)
        url, digest = frozen(c, r)
        removable = c.dataset("Discard on request")
        emit(initialFree=initial, core=r["result"]["hashes"]["core"])
        with remaining(root, reserve + 24 * mib):
            state = c.get("/storage")["usage"]
            refusal = c.post("/versions/" + v["id"] + "/preview", recipe, expected=429)
            assert refusal["error"]["code"] == "DISK_RESERVE"
            assert c.get("/storage")["usage"]["scratch"] == 0
            emit(free=state["free"], refusal="worker", headroom=state["diskAvailable"])
        with remaining(root, reserve + 8 * mib):
            state = c.get("/storage")["usage"]
            assert state["warning"] == "CAPACITY" and state["diskAvailable"] == 0
            for _ in range(25):
                refusal = c.post("/datasets/" + d + "/drafts", raw, expected=429)
                assert refusal["error"]["code"] == "DISK_RESERVE"
            usage = c.get("/storage")["usage"]
            assert usage["reserved"] == usage["scratch"] == usage["staging"] == 0
            assert usage["catalogue"] == state["catalogue"]
            assert package == c.export(r)
            preview, h = c.call("GET", "/datasets/" + removable + "/deletion-preview")
            c.call(
                "DELETE",
                "/datasets/" + removable,
                dict(confirmation="delete dataset and dependent records", revision=preview["revision"]),
                match=h["ETag"],
            )
            c.get("/datasets/" + removable + "/drafts", expected=404)
            assert free() >= reserve
            emit(free=state["free"], refusals=25, export=True, removal=True)
        for step in (block, 0, -block):
            with remaining(root, reserve + step):
                state = c.get("/storage")
                status = probe(host, "/readyz")
                assert state["usage"]["free"] == free() == reserve + step
                assert state["healthy"] is (step >= 0)
                assert status == (200 if step >= 0 else 503)
                assert probe(host, "/healthz") == 200
                assert sha(c.get(url, raw=True)) == digest
                assert c.get("/runs/" + r["id"]) == r
                assert free() == reserve + step
                emit(free=free(), ready=status, receipt=True, read=True)
        check(v, c.replay(v, package), 0)
    # No valid destination can be created at the reserve with no free margin.
    for operation in ("backup", "controls"):
        dest = root / ("blocked-" + operation)
        with remaining(root, reserve):
            result = subprocess.run(
                [binary, operation, "--data", lib, "--out", dest], capture_output=True, timeout=20
            )
            emit(operation=operation, refused=result.returncode != 0, created=dest.exists(), free=free())
            assert result.returncode and not dest.exists() and free() >= reserve
    administration(root, lib, limits, r)
    with service(lib, False, executable=binary) as (host, code, _):
        c = Client(host, code)
        check(v, c.replay(v, package), 0)
        assert c.get("/runs/" + r["id"]) == r
        emit(reopened=True, replayed=True)


def main():
    check_mount()
    before = free()
    with tempfile.TemporaryDirectory(dir=disk, prefix="lite-compute-dev-reserve-") as location:
        study(Path(location))
    assert free() >= before - mib
    emit(complete=True, free=free())


if __name__ == "__main__":
    main()
