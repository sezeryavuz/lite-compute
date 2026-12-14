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
factor = re.compile(r"[a-zA-Zµμ%0-9][a-zA-Zµμ%0-9._-]*(?:\^-?[1-9][0-9]?)?")
scale = 1_000_000
largest = 10**15 - 1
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


def check_units(response, slope):
    def source(label):
        require(0 < len(label) <= 32)
        for term in re.split(r"[*/]", label):
            require(factor.fullmatch(term))
            base = term.split("^")[0]
            require(base != "mixed" and (base != "K" or label == "K"))

    source(response)
    numerator = "deltaK" if response == "K" else response
    # The receipt omits x. Check that at least one declared unit could
    # have produced this label under the exact reader's quotient rule.
    if slope in ("1", numerator):
        return
    require(slope.startswith(numerator + "/"))
    denominator = slope[len(numerator) + 1 :]
    if "/" in denominator or "*" in denominator:
        require(denominator.startswith("(") and denominator.endswith(")"))
        denominator = denominator[1:-1]
    source(denominator)
    require(denominator not in ("1", "K", numerator))


def check_moments(n, mean, intercept, slope, sse, r2):
    """Necessary conditions for the sums of integer millionths, without row access."""

    def total(average):
        value = n * scale * average
        require(value.denominator == 1 and abs(value) <= n * largest)
        return int(value)

    def squares(centered, first):
        # Every integer and its square have the same parity.
        raw = centered + Fraction(first * first, n)
        require(raw.denominator == 1 and raw <= n * largest**2)
        require((int(raw) - first) % 2 == 0)
        remainder = first % n
        require(n * centered >= remainder * (n - remainder))

    sy = total(mean)
    require(sse >= 0)
    if slope == 0:
        require(intercept == mean)
        require((r2 is None) if sse == 0 else r2 == 0)
        squares(sse * scale**2, sy)
        return
    require(r2 is not None and 0 < r2 <= 1)
    sx = total((mean - intercept) / slope)
    if sse == 0:
        # Distinct integer predictors on this line must differ by at least
        # the denominator of its reduced slope.
        require(r2 == 1 and max(abs(slope.numerator), slope.denominator) <= 2 * largest)
        require((intercept * scale * slope.denominator).denominator == 1)
        return
    require(r2 < 1)
    yy = sse * scale**2 / (1 - r2)
    xx = yy * r2 / slope**2
    squares(yy, sy)
    squares(xx, sx)
    require((xx * slope + Fraction(sx * sy, n)).denominator == 1)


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
    check_units(e["unit"], e["slope"]["unit"])
    mean = rational(e["mean"])
    if "sum" in keys:
        require(rational(e["sum"]) == mean * n)
    sse = rational(e["sse"])
    r2 = None if e["r2"] is None else rational(e["r2"])
    check_moments(n, mean, rational(e["intercept"]["value"]), rational(e["slope"]["value"]), sse, r2)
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
    require(all(warnings.count(key) <= 1 for key in ("NARROW_RANGE", "INTERCEPT_EXTRAPOLATION")))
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
