"""Bundle upstream copyright and license texts with the offline runtime."""

# SPDX-License-Identifier: Apache-2.0
import os
import shutil
import sys
import tarfile
from pathlib import Path

from runtime import fetch

url = "https://codeload.github.com/astral-sh/python-build-standalone/tar.gz/refs/tags/20261211"
digest = "edefda057867264524659d0d57e0e2870a865836d03eebfb5e8dbadb960bf242"
target = Path(sys.argv[1])
cache = Path(os.getenv("LC_DOWNLOADS", "build/downloads"))
cache.mkdir(exist_ok=True, parents=True)
archive = cache / "python-notices-20261211.tar.gz"
fetch(archive, url, digest)
out = target / "licenses/standalone"
out.mkdir(exist_ok=True, parents=True)
with tarfile.open(archive, "r:gz") as source:
    for item in source:
        name = Path(item.name)
        if len(name.parts) == 2 and name.name.startswith("LICENSE") and item.isfile():
            (out / name.name).write_bytes(source.extractfile(item).read())
assert (out / "LICENSE.cpython.txt").exists()
for name in ["LICENSE", "NOTICE", "THIRD_PARTY.md"]:
    shutil.copyfile(name, target / name)
