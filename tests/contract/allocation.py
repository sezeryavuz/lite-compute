"""Worker budgets on a clean library and on reopening the same profile."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import tempfile
from pathlib import Path

import motion
from client import Client, service
from domain import col, method_id, source

MIB = 2**20
# Worker memory, query buffer, scratch, elapsed time.
BUDGETS = {"small": (704, 192, 512, 90), "laptop": (704, 192, 1024, 120), "large": (1536, 768, 8192, 600)}


def verify(root, profile, binary):
    heavy, buffer, space, wall = BUDGETS[profile]
    with service(root, profile=profile, executable=binary) as (host, code, _):
        c = Client(host, code)
        measurement = source(c, [(n,) for n in (1, 3, 7)], [col("v", "int64", unit="m")])
        spec = dict(method=method_id("describe"), response="v", floatReview=True)
        version = c.upload(c.dataset("Motion"), motion.raw, motion.schema)
        both = [(measurement, spec, heavy, buffer, space), (version, motion.recipe, 320, 0, 64)]
    with service(root, False, executable=binary) as (host, code, _):
        c = Client(host, code)
        for v, req, memory, query, scratch in both:
            path = "/versions/" + v["id"]
            draft, h = c.call("POST", path + "/preview", req)
            estimate = draft["estimate"]
            print(profile, req["method"], estimate, flush=True)
            assert estimate["memoryMiB"] == memory, (estimate, memory)
            assert estimate["deadlineSeconds"] == wall
            assert estimate["bufferMiB"] == query
            assert estimate["scratchBytes"] == scratch * MIB
            run = c.wait(c.post(path + "/jobs", req, match=h["ETag"], expected=202))
            if req is motion.recipe:
                motion.check(v, run, 0)
            else:
                assert run["result"]["estimates"]["groups"]["all"]["median"] == 3
            assert c.get("/storage")["usage"]["scratch"] == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--profiles", choices=BUDGETS, nargs="+", default=["small", "laptop"])
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-budget-") as tmp:
        for profile in args.profiles:
            verify(Path(tmp) / profile, profile, args.binary)
