"""Acquire pinned archives, prune development files and check the installed tree."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import http.client
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

here = Path(__file__).resolve().parent


def sha(file):
    with file.open("rb") as source:
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def tree(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Expected physical runtime directory")
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()):
        if path.is_symlink():
            target = os.readlink(path)
            if "/" in target or target in {".", ".."}:
                raise ValueError("unexpected symlink")
            value = "L" + target
        elif path.is_file() and path.stat().st_nlink == 1:
            value = "F" + sha(path)
        elif path.is_dir() and next(path.iterdir(), None) is not None:
            continue
        else:
            raise ValueError("unexpected file")
        digest.update((path.relative_to(root).as_posix() + "\0" + value + "\n").encode())
    return digest.hexdigest()


def timing(step, start, **values):
    if os.environ.get("LC_SETUP_TIMING") == "1":
        report = dict(step=step, nanoseconds=time.monotonic_ns() - start, **values)
        print("Setup timing", json.dumps(report, separators=(",", ":")), flush=True)


class HTTPSOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise ValueError("insecure redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(path, url):
    """Fetch one pinned build input. Never change TLS policy or transport on failure."""
    if not url.startswith("https://"):
        sys.exit("Build inputs require HTTPS")
    use_curl = shutil.which("curl")
    for attempt in range(2):
        try:
            if use_curl:
                subprocess.run(
                    [
                        "curl",
                        "-q",
                        "--proto",
                        "=https",
                        "--proto-redir",
                        "=https",
                        "--connect-timeout",
                        "30",
                        "--retry",
                        "3",
                        "--retry-max-time",
                        "180",
                        "-fsSL",
                        url,
                        "-o",
                        str(path),
                    ],
                    check=True,
                    stderr=subprocess.PIPE,
                )
            else:
                opener = urllib.request.build_opener(HTTPSOnly)
                with opener.open(url, timeout=90) as stream, path.open("xb") as output:
                    shutil.copyfileobj(stream, output)
            return
        except subprocess.CalledProcessError as exc:
            # Error 35 covers many handshake failures. Only the explicit
            # receive timeout gets a second invocation. Curl already
            # handles ordinary timeout and transient HTTP retries.
            if exc.returncode == 28:
                break
            if (
                exc.returncode != 35
                or (exc.stderr or b"").strip() != b"curl: (35) Recv failure: Operation timed out"
            ):
                sys.exit("HTTPS build download failed. Check connectivity and certificate trust.")
        except urllib.error.URLError as exc:
            if not isinstance(exc.reason, TimeoutError):
                sys.exit("HTTPS build download failed. Check connectivity and certificate trust.")
        except TimeoutError:
            pass
        except (OSError, ValueError, http.client.HTTPException):
            sys.exit("HTTPS build download failed. Check connectivity, trust and local storage.")
        if not attempt:
            path.unlink(missing_ok=True)
            time.sleep(1)
    sys.exit("Build download timed out. No archive was accepted. Check connectivity and try again.")


def fetch(path, url, expected):
    if path.is_symlink():
        sys.exit("Unexpected link in download cache")
    downloaded = False
    if not path.exists() and not os.environ.get("LC_OFFLINE"):
        with tempfile.TemporaryDirectory(prefix="acquire-", dir=path.parent) as tmp:
            temp = Path(tmp) / "download"
            start = time.monotonic_ns()
            download(temp, url)
            duration = time.monotonic_ns() - start
            if (
                temp.is_symlink()
                or not temp.is_file()
                or temp.lstat().st_nlink != 1
                or sha(temp) != expected
            ):
                sys.exit("Artifact digest mismatch")
            temp.replace(path)
            downloaded = True
    if not path.is_file() or path.lstat().st_nlink != 1 or sha(path) != expected:
        sys.exit("Missing archive or digest mismatch")
    if downloaded and os.environ.get("LC_SETUP_TIMING") == "1":
        report = dict(step="download", nanoseconds=duration, bytes=path.stat().st_size, sha256=expected)
        print("Setup timing", json.dumps(report, separators=(",", ":")), flush=True)


def prune(runtime):
    for path in (runtime / "lib/python3.13/site-packages").glob("pip*"):
        if path.is_dir():
            shutil.rmtree(path)
    for path in (runtime / "bin").iterdir():
        if path.name not in {"python3.13", "python3", "python"}:
            path.unlink()
    for path in (runtime / "lib").iterdir():
        if path.name.startswith(("itcl", "tk", "tcl", "thread", "libtcl", "libncurses", "pkgconfig")):
            if path.is_file() or path.is_symlink():
                path.unlink()
            else:
                shutil.rmtree(path)
    for name in [
        "include",
        "share",
        "lib/python3.13/ensurepip",
        "lib/python3.13/idlelib",
        "lib/python3.13/tkinter",
        "lib/python3.13/turtledemo",
        "lib/python3.13/venv",
    ]:
        if (runtime / name).is_dir():
            shutil.rmtree(runtime / name)
    for path in list(runtime.rglob("tests")) + list(runtime.rglob("__pycache__")):
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)


def main():
    machine = {"x86_64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
    target = sys.argv[1] if len(sys.argv) > 1 else sys.platform + "-" + machine[platform.machine()]
    lock = json.loads((here / "runtime.lock.json").read_text())[target]
    dest = Path(sys.argv[2] if len(sys.argv) > 2 else "build") / target
    cache = Path(os.getenv("LC_DOWNLOADS", "build/downloads"))
    cache.mkdir(parents=True, exist_ok=True)
    dest.mkdir(parents=True, exist_ok=True)
    runtime = dest / "python"
    if runtime.exists():
        sys.exit("Use an empty build directory for a new runtime")
    for expected, url in lock:
        path = cache / url.split("/")[-1]
        fetch(path, url, expected)
        if path.suffix == ".whl":
            with zipfile.ZipFile(path) as wheel:
                wheel.extractall(runtime / "lib/python3.13/site-packages")
        else:
            subprocess.run(["tar", "-xzf", str(path), "-C", str(dest)], check=True)
    prune(runtime)
    if tree(runtime) != json.loads((here / "runtime.tree.json").read_text())[target]:
        sys.exit("Installed runtime differs from reviewed contents")
    shutil.copyfile(here / "runtime.lock.json", dest / "runtime.lock.json")
    print(target, "runtime assembled")


if __name__ == "__main__":
    main()
