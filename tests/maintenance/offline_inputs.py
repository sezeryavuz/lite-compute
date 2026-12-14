"""Test the explicit build input set without a network, Docker or real archives."""

# SPDX-License-Identifier: Apache-2.0
import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "packaging"))
import offline


def refused(function):
    try:
        function()
    except (ValueError, OSError, SystemExit):
        return
    raise AssertionError("Unverified input accepted")


def fixture(directory, name, contents):
    with tarfile.open(directory / (name + ".tar"), "x:", format=tarfile.USTAR_FORMAT) as output:
        for key in sorted(contents):
            data = contents[key]
            header = tarfile.TarInfo(key)
            header.size = len(data)
            output.addfile(header, io.BytesIO(data))
    path = directory / (name + ".tar")
    raw = path.read_bytes()
    path.unlink()
    (directory / (name + ".sha256")).write_text(hashlib.sha256(raw).hexdigest() + "  " + name + ".tar\n")
    return raw


def check(tmp):
    folders = tmp / "offline"
    folders.mkdir()
    shutil.copyfile("offline/unpack.sh", folders / "unpack.sh")
    cache = tmp / "build/downloads"
    cache.mkdir(parents=True)
    modules = tmp / "build/_modules/pkg/mod/cache/download"
    prefix = "example.test/a/@v/v1.0.0"
    data = {
        prefix + ".info": b'{"Time":"2026-01-03T08:03:15Z","Version":"v1.0.0"}\n',
        prefix + ".zip": b"test package",
        prefix + ".mod": b"module example.test/a",
    }
    for key, value in data.items():
        (modules / key).parent.mkdir(exist_ok=True, parents=True)
        (modules / key).write_bytes(value)
    sample = json.loads(data[prefix + ".info"])
    info = modules / (prefix + ".info")
    info.write_text(json.dumps(dict(sample, Extra="private-marker")))
    original = info.read_bytes()
    mod = folders / "modules.tar"
    control = fixture(folders, "modules", data)
    sources = json.loads(Path("packaging/runtime.lock.json").read_bytes())
    target, other = offline.targets
    content = {url.split("/")[-1]: pin.encode() for pin, url in sources[target]}
    content[offline.notices] = b"notices"
    numerical = fixture(folders, target, content)
    fixture(folders, other, {"x": b"other"})
    (cache / "unrelated").write_text("private-marker")
    (cache / offline.notices).write_bytes(content[offline.notices])
    runtime = folders / (target + ".tar")

    calls = []

    def download(path, url, pin):
        assert path == cache / url.split("/")[-1] and [pin, url] in sources[target]
        calls.append(url)
        with path.open("xb") as sink:
            sink.write(pin.encode())

    def prepare(mode="cache"):
        offline.prepare(tmp, target, mode)

    with (
        patch.dict(offline.inventory, {"modules": {"example.test/a@v1.0.0": {}}}),
        patch.object(offline, "fetch", download),
        contextlib.redirect_stdout(io.StringIO()) as output,
    ):
        refused(lambda: offline.prepare(tmp, "../other", "acquire"))
        refused(lambda: offline.prepare(tmp, target, "automatic"))
        refused(lambda: prepare("check"))
        refused(prepare)
        assert not calls and not mod.exists() and not runtime.exists()
        prepare("acquire")
        prepare("check")
        prepare()
        prepare("acquire")
        assert calls == [url for _, url in sources[target]]
        assert mod.read_bytes() == control and runtime.read_bytes() == numerical
        assert b"private-marker" not in control + numerical
        assert "private-marker" not in output.getvalue()
        runtime.write_bytes(numerical[:-1] + b"z")
        refused(prepare)
        assert runtime.read_bytes()[-1:] == b"z"
        runtime.write_bytes(numerical)
        for path in [runtime, folders / "modules.sha256", mod]:
            alias = tmp / "alias"
            alias.hardlink_to(path)
            refused(prepare)
            alias.unlink()
            path.rename(alias)
            path.symlink_to(alias)
            refused(prepare)
            path.unlink()
            alias.rename(path)
        extra = folders / "unlisted"
        extra.write_bytes(b"extra")
        refused(prepare)
        extra.unlink()
        os.mkfifo(extra)
        refused(prepare)
        extra.unlink()
        pin = folders / "modules.sha256"
        old = pin.read_bytes()
        pin.write_bytes(old.replace(b"modules.tar", b"unlisted"))
        refused(prepare)
        pin.write_bytes(old)
        mod.unlink()
        for invalid in [dict(sample, Time="invalid"), dict(sample, Version="v1.0.1")]:
            info.write_text(json.dumps(invalid))
            refused(prepare)
        info.write_bytes(original)
        zipped = modules / (prefix + ".zip")
        zipped.write_bytes(b"changed package")
        refused(prepare)
        assert not mod.exists()
        zipped.write_bytes(data[prefix + ".zip"])
        otherdir = tmp / "copy"
        modules.rename(otherdir)
        modules.symlink_to(otherdir)
        refused(prepare)
        modules.unlink()
        otherdir.rename(modules)
        with patch.object(offline.os, "link", side_effect=FileExistsError):
            refused(prepare)
        assert not mod.exists()
        prepare()
        assert mod.read_bytes() == control and runtime.read_bytes() == numerical
        assert not list((tmp / "build").glob("acquire-*"))


if __name__ == "__main__":
    allowed = {"!offline/unpack.sh"}
    for part in offline.names:
        allowed.update({"!offline/" + part + suffix for suffix in (".tar", ".sha256")})
    rules = Path(".dockerignore").read_text().splitlines()
    assert {line for line in rules if line.startswith("!offline")} == allowed
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-inputs-") as temp:
        check(Path(temp).resolve())
    print("Offline input allowlist, corruption, cache, link and interrupted publication checks passed")
