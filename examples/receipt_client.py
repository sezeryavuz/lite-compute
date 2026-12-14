"""Compare two distinct exact-line receipts using a scoped loopback grant."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import http.client
import json
import re
import secrets
import sys
from fractions import Fraction

identifier = re.compile("[A-Z2-7]{26}")
symbol = re.compile(r"[a-zA-Zµμ%0-9][-a-zA-Zµμ%0-9/.*^_()]{0,66}")
method = "ols1@1.0.0"
intent = {"mode": "receipt", "audience": "lab"}
limit = 65536


def require(ok):
    if not ok:
        raise ValueError("Invalid request or receipt")


def unique(entries):
    data = dict(entries)
    require(len(data) == len(entries))
    return data


def invalid_number(_):
    raise ValueError("Invalid numeric constant")


def decode(data, *, exact=False):
    return json.loads(
        data.decode("utf-8"),
        object_pairs_hook=unique,
        parse_constant=invalid_number,
        parse_float=invalid_number if exact else float,
    )


def rational(text):
    require(re.fullmatch(r"-?(?:0|[1-9][0-9]{0,127})/[1-9][0-9]{0,127}", text))
    number = Fraction(text)
    require(f"{number.numerator}/{number.denominator}" == text)
    return number


def measure(item):
    require(set(item) == {"unit", "value", "display"} and symbol.fullmatch(item["unit"]))
    value = rational(item["value"])
    shown = round(value * 1_000_000)
    whole, fraction = divmod(abs(shown), 1_000_000)
    require(item["display"] == f"{'-' if shown < 0 else ''}{whole}.{fraction:06d}")
    return value != 0 and shown == 0


def validate(row, run):
    require(set(row) == {"run", "method", "reproducible", "counts", "estimates", "warnings"})
    require(row.pop("run") == run and row["method"] == method and row["reproducible"] is False)
    counts, e = row["counts"], row["estimates"]
    require(set(counts) == {"total", "selected", "used"} and all(type(x) is int for x in counts.values()))
    n = counts["used"]
    require(3 <= n <= counts["selected"] <= counts["total"] <= 50000)
    keys = {"slope", "intercept", "mean", "n", "unit", "sse", "r2"}
    if e["unit"] != "K":
        keys.add("sum")
    require(set(e) == keys and type(e["n"]) is int and e["n"] == n)
    require(e["intercept"]["unit"] == e["unit"])
    rounded = sum(measure(e[k]) for k in ("intercept", "slope"))
    mean = rational(e["mean"])
    if "sum" in keys:
        require(rational(e["sum"]) == mean * n)
    sse = rational(e["sse"])
    require(sse >= 0)
    if e["r2"] is None:
        require(sse == 0 and rational(e["slope"]["value"]) == 0)
    else:
        r2 = rational(e["r2"])
        require(0 <= r2 <= 1 and (sse == 0) == (r2 == 1))
    warnings = [] if row["warnings"] is None else row["warnings"]
    require(isinstance(warnings, list))
    expected = {
        "MISSING_PAIR": n < counts["selected"],
        "SMALL_N": n < 10,
        "PERFECT_FIT": sse == 0,
        "CONSTANT_RESPONSE_R2_UNDEFINED": e["r2"] is None,
        "ROUNDED_TO_ZERO": rounded,
    }
    require(set(warnings) <= expected.keys() | {"NARROW_RANGE", "INTERCEPT_EXTRAPOLATION"})
    require(all(warnings.count(key) == value for key, value in expected.items()))
    core = {k: e[k] for k in ("n", "sse", "r2")}
    core.update({k: e[k]["value"] for k in ("intercept", "slope")})
    canonical = json.dumps(core, sort_keys=True, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(canonical).hexdigest()


def compare(spec):
    require(set(spec) == {"api", "original", "replay", "port", "token"} and spec["api"] == "v1")
    require(all(identifier.fullmatch(spec[k]) for k in ("original", "replay")))
    require(spec["original"] != spec["replay"] and re.fullmatch("[A-Z2-7]{52}", spec["token"]))
    port = spec["port"]
    require(type(port) is int and 1 <= port <= 65535)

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
            require(r.status == (201 if match else 200))
            media = "application/octet-stream" if raw else "application/json"
            require(r.headers.get_all("Content-Type") == [media])
            data = r.read(limit + 1)
            require(0 < len(data) <= limit and spec["token"].encode() not in data)
            return (data if raw else decode(data)), r.getheader("ETag")
        finally:
            c.close()

    descriptor, _ = call("/methods/" + method)
    require(descriptor["id"] == method and descriptor["available"] is True)
    seen = set()

    def receipt(run):
        path = f"/runs/{run}/exports"
        m, tag = call(path + "/preview", intent)
        require(re.fullmatch('"[0-9a-f]{64}"', tag))
        require(set(m) == {"mode", "audience", "format", "parts"} and m["format"] == "litecompute@1")
        require(
            all(m[k] == v for k, v in intent.items())
            and type(m["parts"]) is list
            and len(m["parts"]) == 1
        )
        item = m["parts"][0]
        require(set(item) == {"label", "bytes", "sha256"} and item["label"] == "result.json")
        require(type(item["bytes"]) is int and 0 < item["bytes"] <= limit)
        require(re.fullmatch("[a-f0-9]{64}", item["sha256"]))
        ex, _ = call(path, intent, tag)
        require(set(ex) == {"run", "id", "manifest"} and ex["run"] == run)
        require(ex["manifest"] == m and type(ex["manifest"]["parts"][0]["bytes"]) is int)
        require(identifier.fullmatch(ex["id"]) and ex["id"] not in seen)
        seen.add(ex["id"])
        data, _ = call("/exports/" + ex["id"] + "/parts/result.json", raw=True)
        require(len(data) == item["bytes"] and hashlib.sha256(data).hexdigest() == item["sha256"])
        row = decode(data, exact=True)
        digest = validate(row, run)
        return row, digest

    left, original = receipt(spec["original"])
    right, comparison = receipt(spec["replay"])

    def slope(result):
        item = result["estimates"]["slope"]
        return str(rational(item["value"])), item["unit"]

    first, unit = slope(left)
    second, other = slope(right)
    output = dict(
        sameSummary=left == right,
        slope=first,
        unit=unit,
        counts=left["counts"],
        comparisonSlope=second,
        comparisonUnit=other,
        coreSHA256=original,
        comparisonSHA256=comparison,
    )
    require(spec["token"] not in json.dumps(output))
    return output


if __name__ == "__main__":
    try:
        data = sys.stdin.buffer.read(4097)
        require(len(data) <= 4096)
        print(json.dumps(compare(decode(data, exact=True))))
    except (
        ValueError,
        OSError,
        http.client.HTTPException,
        KeyError,
        TypeError,
        ArithmeticError,
        AttributeError,
        IndexError,
        RecursionError,
    ):
        sys.exit("No verified summary. Check the local service, version and grant.")
