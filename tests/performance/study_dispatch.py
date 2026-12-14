"""Allowlisted evidence from the disconnected service's own synthetic receipts."""

# SPDX-License-Identifier: Apache-2.0
import math
import re
import struct

# Checked separately against the contract. The in-container client reads
# the test directory and the synthetic examples only.
targets = {
    "amd64": "Barcelona Cooperlake Haswell Katmai Nehalem Prescott Sandybridge SapphireRapids SkylakeX Zen".split(),
    "arm64": "ARMV8 CortexA57 CortexA72 CortexA76 NeoverseN1 NeoverseV1 NeoverseV2 ThunderX2T99".split(),
}


def checked(name, record):
    """Copy only the expected fields, without guessing the library from the answer."""
    fields = {"arch", "targets"}
    if name == "C":
        fields.add("solverBits")
    if name not in ("B", "C") or type(record) is not dict or set(record) != fields:
        raise ValueError("Unexpected library observation")
    arch = record["arch"]
    labels = record["targets"]
    if (
        type(arch) is not str
        or arch not in targets
        or type(labels) is not list
        or len(labels) not in (0, 2)
        or not all(type(x) is str and x in targets[arch] for x in labels)
    ):
        raise ValueError("Invalid library target")
    # The empty array explicitly means the worker did not identify a pair.
    # The two names need not be equal. Keep observation order.
    result = {"arch": arch, "targets": list(labels)}
    if name == "C":
        bits = record["solverBits"]
        if type(bits) is not str or not re.fullmatch("[0-9a-f]{16}", bits):
            raise ValueError("Missing solver comparison")
        value = struct.unpack(">d", bytes.fromhex(bits))[0]
        if not 0 <= value <= 1e-12:
            raise ValueError("Solver comparison outside tolerance")
        result["solverBits"] = bits
    return result


def capture(name, run):
    if name not in ("A", "B", "C"):
        raise ValueError("Unexpected study")
    env = run["environment"]
    if name == "A":
        if "blasTargets" in env:
            raise ValueError("Unexpected library on the exact path")
        return None
    runtime = env["runtime"]
    if env["os"] != "linux" or not runtime["blas"] == runtime["lapack"] == "OpenBLAS":
        raise ValueError("Expected the Linux numerical runtime")
    if "blasTargets" not in env:
        return None
    record = {"arch": env["arch"], "targets": env["blasTargets"]}
    if name == "C":
        delta = run["result"]["estimates"]["qrDifference"]
        if type(delta) not in (int, float) or not 0 <= delta <= 1e-12:
            raise ValueError("Invalid solver comparison")
        record["solverBits"] = struct.pack(">d", delta).hex()
    return checked(name, record)


def studies(items, *, allow_legacy=False):
    """Build the public summary after checking the private client response."""
    if type(items) is not dict or set(items) != set("ABC"):
        raise ValueError("Expected three synthetic studies")
    output = {}
    for name, item in items.items():
        digest = item["hashes"]["core"]
        if type(digest) is not str or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Invalid core digest")
        elapsed, fit = item["elapsed"], item["fit"]
        if not all(type(x) in (int, float) for x in (elapsed, fit)) or not 0 < fit <= elapsed < math.inf:
            raise ValueError("Invalid study timing")
        entry = output[name] = {"core": digest, "elapsed": elapsed, "fit": fit}
        if "numerics" in item:
            entry["numerics"] = checked(name, item["numerics"])
        elif name != "A" and not allow_legacy:
            raise ValueError("The current build needs its own library observation")
    b, c = [output[name].get("numerics", {}).get("arch") for name in "BC"]
    if b != c:
        raise ValueError("Inconsistent runtime architectures")
    return output
