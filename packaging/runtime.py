"""Acquire checksum-pinned binaries at build time. No dependency resolution."""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

here = Path(__file__).resolve().parent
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
    if not path.exists():
        subprocess.run(["curl", "--proto", "=https", "--retry", "3", "-fsSL", url,
                        "-o", str(path)], check=True)
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        sys.exit("Artifact digest mismatch")
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as wheel:
            wheel.extractall(runtime / "lib/python3.13/site-packages")
    else:
        subprocess.run(["tar", "-xzf", str(path), "-C", str(dest)], check=True)

for path in (runtime / "lib/python3.13/site-packages").glob("pip*"):
    if path.is_dir():
        shutil.rmtree(path)
for path in (runtime / "bin").glob("pip*"):
    path.unlink()
for name in ["include", "lib/python3.13/ensurepip", "lib/python3.13/idlelib",
             "lib/python3.13/tkinter", "lib/python3.13/turtledemo"]:
    if (runtime / name).is_dir():
        shutil.rmtree(runtime / name)
for path in list(runtime.rglob("tests")) + list(runtime.rglob("__pycache__")):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
shutil.copyfile(here / "runtime.lock.json", dest / "runtime.lock.json")
print(target, "runtime assembled")
