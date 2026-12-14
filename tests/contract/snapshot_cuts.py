"""SIGKILL at the private-copy, publication and restore boundaries."""

# SPDX-License-Identifier: Apache-2.0
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from client import Client, service, sha
from formats import col
from motion import check, raw, recipe, schema
from upgrade import admin


def stop(binary, root, boundary, *args):
    result = subprocess.run(
        [binary, *args],
        capture_output=True,
        timeout=25,
        env={"HOME": str(root), "PATH": "/usr/bin:/bin", "LC_TRIAL_BOUNDARY": boundary},
    )
    assert result.returncode == -signal.SIGKILL and not result.stdout, (boundary, result.returncode)


def trial(exe, alternate, root):
    library = root / "source"
    marker = b"DISPOSABLE-REVIEW-ONLY"
    with service(library, executable=exe) as (host, code, _):
        c = Client(host, code)
        d = c.dataset("Motion")
        v = c.upload(d, raw, schema)
        r = c.fit(v, recipe)
        payload = c.export(r)
        withdrawn = c.dataset("Withdraw after backup")
        v2 = c.upload(withdrawn, raw, schema)
        interim = c.post("/datasets/" + d + "/drafts", b"label\n" + marker + b"\n")
        draft = "/drafts/" + interim["id"]
        c.call("PUT", draft + "/schema", dict(format="csv", columns=[col("label", "text")]))
    assert marker in (library / "catalog.sqlite").read_bytes()
    for name in ("private", "filtered", "catalogue", "objects", "index"):
        folder = root / ("backup-" + name)
        stop(alternate, root, "backup." + name, "backup", "--data", library, "--out", folder)
        assert all(marker not in path.read_bytes() for path in folder.rglob("*") if path.is_file()), name
        index = folder / "index.json"
        assert index.exists() == (name == "index")
        assert (folder / "catalog.sqlite").exists() == (name not in ("private", "filtered"))
        if name == "private":
            scratch = list((library / "scratch").glob("lc-*/catalog.sqlite"))
            assert len(scratch) == 1 and marker in scratch[0].read_bytes()
        with service(library, False, executable=exe) as (host, code, _):
            c = Client(host, code)
            assert c.get(draft)["table"]["sample"] == [[marker.decode()]]
            assert c.get("/runs/" + r["id"]) == r
            assert not any((library / "scratch").iterdir())
        if index.exists():
            assert (
                int(
                    admin(
                        exe, root, "verify-backup", "--from", folder, "--sha256", sha(index.read_bytes())
                    )
                )
                > 0
            )
        else:
            admin(exe, root, "verify-backup", "--from", folder, "--sha256", "0" * 64, ok=False)

    final = root / "snapshot"
    digest = admin(exe, root, "backup", "--data", library, "--out", final)
    with service(library, False, executable=exe) as (host, code, _):
        Client(host, code).post("/datasets/" + withdrawn + "/revoke")
    controls = root / "controls"
    signature = admin(exe, root, "controls", "--data", library, "--out", controls)
    args = ["--from", final, "--sha256", digest, "--controls", controls, "--controls-sha256", signature]
    for name in ("marker", "catalogue", "objects", "verified", "unmarked"):
        dest = root / ("restore-" + name)
        stop(alternate, root, "restore." + name, "restore", "--data", dest, *args)
        pending = dest / "RESTORING"
        if name != "unmarked":
            assert pending.read_text() == digest
            admin(exe, root, "serve", "--port", "0", "--data", dest, ok=False)
            admin(exe, root, "restore", "--data", dest, *args, ok=False)
            assert pending.read_text() == digest
        else:
            assert not pending.exists()
            with service(dest, False, executable=exe) as (host, code, _):
                c = Client(host, code)
                c.get("/versions/" + v2["id"], expected=404)
                c.get(draft, expected=404)
                assert c.get("/runs/" + r["id"]) == r
                check(v, c.replay(v, payload), 0)
        assert sha((final / "index.json").read_bytes()) == digest
    print("Five interrupted backups and five restores preserved the saved research and withdrawal")


if __name__ == "__main__":
    exe, alternate = [Path(name).resolve(strict=True) for name in sys.argv[1:]]
    assert exe != alternate and alternate.name.startswith("lite-compute-dev-cuts-")
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-snapshot-") as tmp:
        trial(exe, alternate, Path(tmp))
