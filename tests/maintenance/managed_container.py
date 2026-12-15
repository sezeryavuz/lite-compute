"""Exercise a second deployment profile without changing the application image."""

# SPDX-License-Identifier: Apache-2.0
import base64
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path[:0] = ["tests/performance", "examples"]
import hosted as h
from pair_host import pair

installer = h.prefix + ":prepare"
service = h.service
revision = h.image.split(":")[1]
limits = ["--cpus", "1", "--memory", "1000000000", "--pids-limit", "1000", "--cap-drop", "ALL"]


def study(mode, folder):
    paths = ["tests", "testdata", "web/examples", "examples"]
    mounts = [f"type=bind,src={h.root / p},dst=/trial/{p},readonly" for p in paths]
    mounts.append(f"type=bind,src={folder},dst=/pair")
    uid, gid = os.getuid() or 65532, os.getgid() or 65532
    if not os.getuid():
        for p in [folder, *folder.rglob("*")]:
            os.chown(p, uid, gid)
    result = h.once(
        mode,
        "-B",
        "/trial/tests/maintenance/managed_study.py",
        mode,
        "/app/litecompute",
        "https://study.example.test:9443",
        "/pair",
        revision,
        mounts=mounts,
        network="container:" + service,
        python=True,
        resource=[
            *limits,
            "--read-only",
            "--tmpfs",
            "/tmp:noexec,nosuid,size=64m,mode=1777",
            "--user",
            f"{uid}:{gid}",
        ],
    )
    assert "Available methods 29 " in result
    print(result, flush=True)


def serve(args, folder, verify=False):
    h.containers.add(service)
    h.docker(
        "run",
        "-d",
        "--name",
        service,
        "--add-host",
        "study.example.test:127.0.0.1",
        *args,
        "managed",
        *(["verify-start"] if verify else []),
    )
    for _ in range(300):
        messages = h.docker("logs", service)
        if "Managed runtime verified " + revision in messages:
            break
        assert h.docker("inspect", "-f", "{{.State.Running}}", service) == "true"
        time.sleep(0.1)
    else:
        raise AssertionError("Startup timeout")
    if verify:
        assert "Isolated restore verified" in messages
        study("resume", folder)
    else:
        study("create", folder)
    h.docker("stop", "-t", "12", service)
    assert h.docker("inspect", "-f", "{{.State.ExitCode}}", service) == "0"
    h.docker("rm", service)
    h.containers.remove(service)


def trial(folder):
    volume = h.prefix + "-managed"
    assert h.docker("volume", "create", volume) == volume
    h.volumes.append(volume)
    flags = [
        "--pull=never",
        "--network",
        "none",
        *limits,
        "--mount",
        f"type=volume,src={volume},dst=/data,volume-nocopy",
        "-e",
        "LC_HOST",
        "-e",
        "LC_LIBRARY_ID",
    ]
    setup = [
        "run",
        "--rm",
        *flags,
        "--read-only",
        "--cap-add",
        "CHOWN",
        "--cap-add",
        "DAC_OVERRIDE",
        installer,
    ]
    public = h.docker(*setup)
    assert public.startswith("Public certificate ")
    h.docker(*setup, ok=False)
    contact = pair(folder, base64.b64decode(public.split()[2], validate=True))
    h.env.update(contact, LC_PUBLIC_PORT="9443")
    settings = [name for k in ("PORT", "LC_PUBLIC_PORT", *contact) for name in ("-e", k)]
    args = [*flags, *settings, h.image]
    h.docker("run", "--rm", *args, "managed-child", ok=False)
    serve(args, folder)
    serve(args, folder, verify=True)


if __name__ == "__main__":
    h.docker("build", "--network", "none", "-t", installer, "cmd/prepare-volume")
    try:
        with tempfile.TemporaryDirectory(prefix=h.prefix) as tmp:
            trial(Path(tmp) / "paired")
    finally:
        h.cleanup()
        h.docker("image", "rm", installer)
