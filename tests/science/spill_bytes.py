"""Hash the specified CSV bytes independently of the spill harness."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import sys


def identity(count, width):
    header = (",".join("x" + str(i) for i in range(width)) + "\n").encode("ascii")
    digest = hashlib.sha256(header)
    template = b"%012d," * (width - 1) + b"%012d\n"
    # Padding repeats every 100,000. Traverse in descending measurement order.
    period = 100000
    tail = [tuple((v + k * 37) % period for k in range(width - 2)) for v in range(period)]
    for value in range(count, 0, -1):
        key = (-value) % 100
        digest.update(template % ((key, value) + tail[value % period]))
    return dict(sourceBytes=len(header) + 13 * width * count, raw=digest.hexdigest())


if __name__ == "__main__":
    assert sys.argv[1:] in ([], ["--large"])
    print(json.dumps(identity(10000000, 40) if "--large" in sys.argv else identity(1500000, 20)))
