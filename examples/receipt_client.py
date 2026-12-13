"""Standalone loopback reader. Accept a one-use JSON request on stdin."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import http.client
import json
import re
import secrets
import sys
from fractions import Fraction


def compare(spec):
    if spec.get("api") != "v1":
        raise ValueError("incompatible version")
    if not all(re.fullmatch("[A-Z2-7]{26}", spec[k]) for k in ("original", "replay")):
        raise ValueError("invalid run ID")
    port = spec["port"]
    if not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("invalid port")

    def call(path, request=None, match=None, raw=False):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        headers = {"Authorization": "Bearer " + spec["token"]}
        body = None
        if request is not None:
            headers.update({"Idempotency-Key": secrets.token_hex(16), "Content-Type": "application/json"})
            body = json.dumps(request)
        if match:
            headers["If-Match"] = match
        try:
            c.request("POST" if request is not None else "GET", "/api/v1" + path, body, headers)
            r = c.getresponse()
            data = r.read(65537)
            if r.status not in {200, 201} or len(data) > 65536:
                raise ValueError("unavailable resource or incompatible response")
            return (data if raw else json.loads(data)), r.getheader("ETag")
        finally:
            c.close()

    method, _ = call("/methods/ols1@1.0.0")
    if method["id"] != "ols1@1.0.0" or not method["available"]:
        raise ValueError("incompatible method")

    def receipt(run):
        path = f"/runs/{run}/exports"
        request = {"mode": "receipt", "audience": "lab"}
        m, tag = call(path + "/preview", request)
        if m["format"] != "litecompute@1" or m["mode"] != "receipt" or len(m["parts"]) != 1:
            raise ValueError("unexpected disclosure")
        item = m["parts"][0]
        if item["label"] != "result.json" or not tag:
            raise ValueError("unreviewed payload")
        ex, _ = call(path, request, tag)
        if ex["manifest"] != m or not re.fullmatch("[A-Z2-7]{26}", ex["id"]):
            raise ValueError("manifest changed")
        data, _ = call("/exports/" + ex["id"] + "/parts/result.json", raw=True)
        if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError("corrupt payload")
        r = json.loads(data)
        if r.pop("run") != run or r["method"] != method["id"] or r["reproducible"] is not False:
            raise ValueError("incompatible receipt")
        return r

    left, right = receipt(spec["original"]), receipt(spec["replay"])
    slope = left["estimates"]["slope"]
    return {
        "sameSummary": left == right,
        "slope": str(Fraction(slope["value"])),
        "unit": slope["unit"],
        "counts": left["counts"],
    }


if __name__ == "__main__":
    try:
        print(json.dumps(compare(json.loads(sys.stdin.buffer.read(4096)))))
    except (ValueError, OSError, http.client.HTTPException, KeyError, TypeError, ZeroDivisionError):
        sys.exit("No verified summary. Check the local service, version and grant.")
