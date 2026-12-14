# SPDX-License-Identifier: Apache-2.0
"""Separate acquisition from execution. This tar contains no project or home directory."""

import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path

spec = Path(__file__).resolve().parent
target = Path(sys.argv[1])
target.mkdir(parents=True, exist_ok=True)
files = {f: (spec / f).read_bytes() for f in ("secondary.R", "r-packages.sha256")}
for row in files["r-packages.sha256"].decode().splitlines():
    digest, filename = row.split()
    match = re.fullmatch(r"(Rcpp|plyr|reshape|WRS2|zoo|sandwich)_[0-9.-]+[.]tar[.]gz", filename)
    if not match:
        raise SystemExit("Unexpected reference package")
    path = target / filename
    if not path.exists():
        if os.environ.get("LC_OFFLINE"):
            raise SystemExit("Missing package for offline verification")
        for folder in ("", "Archive/" + match[1] + "/"):
            reply = subprocess.run(
                [
                    "curl",
                    "-q",
                    "--proto",
                    "=https",
                    "--max-time",
                    "40",
                    "--max-filesize",
                    "10485760",
                    "-fsS",
                    "https://cran.r-project.org/src/contrib/" + folder + filename,
                ],
                stdout=subprocess.PIPE,
            )
            if not reply.returncode and hashlib.sha256(reply.stdout).hexdigest() == digest:
                with path.open("xb") as out:
                    out.write(reply.stdout)
                break
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        raise SystemExit("Unexpected CRAN source digest")
    files[filename] = payload
if len(files) != 8:
    raise SystemExit("Incomplete reference package set")
with tarfile.open(fileobj=sys.stdout.buffer, mode="w|") as tar:
    for name, data in files.items():
        info = tarfile.TarInfo(name)
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
