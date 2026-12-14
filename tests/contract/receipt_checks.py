"""Offline responses an external receipt reader must refuse, even with valid checksums."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import sys
import threading
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, HTTPServer
from itertools import combinations, product
from pathlib import Path

from consumer import read
from motion import vectors

token = "Q" * 52
a, b, export = "A" * 26, "B" * 26, "C" * 26
method = "ols1@1.0.0"


def encode(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def line_case(obj, case):
    """Additional summaries, signed by no authority. Supply consistent file digests."""
    e = obj["estimates"]
    warnings = obj["warnings"]
    slope, intercept = e["slope"], e["intercept"]
    if case in {"constant", "constant_intercept", "zero_with_r2", "flat"}:
        slope.update(value="0/1", display="0.000000")
        if case != "constant_intercept":
            intercept.update(value="4/1", display="4.000000")
        if case == "flat":
            # At x = 0..4 the responses [4,5,2,5,4] have zero covariance.
            e.update(r2="0/1", sse="6/1")
            warnings.remove("PERFECT_FIT")
        elif case != "zero_with_r2":
            e.update(r2=None)
            warnings.append("CONSTANT_RESPONSE_R2_UNDEFINED")
    if case == "nonzero_at_zero_r2":
        e.update(r2="0/1", sse="6/1")
        warnings.remove("PERFECT_FIT")
    if case == "fractional_sum":
        e.update(mean="1/3", sum="5/3")
    if case == "fractional_x":
        slope.update(value="3/1", display="3.000000")
    if case == "too_large":
        e.update(mean="1000000000/1", sum="5000000000/1")
    if case in {"sum_of_squares", "sum_parity", "x_squares"}:
        warnings.remove("PERFECT_FIT")
        # In millionths the centred response sum of squares would be
        # fractional, odd with an even sum, or incompatible with the slope.
        e.update(
            r2="1/2",
            sse={
                "sum_of_squares": "1/3",
                "sum_parity": "1/2000000000000",
                "x_squares": "1/1000000000000",
            }[case],
        )
    if case == "cross_product":
        # In millionths xx = yy = 2, but xy = 2/3 with mean predictor zero.
        warnings.remove("PERFECT_FIT")
        warnings.append("NARROW_RANGE")
        slope.update(value="1/3", display="0.333333")
        intercept.update(value="4/1", display="4.000000")
        e.update(r2="1/9", sse="1/562500000000")
    if case in {"slope_numerator", "slope_denominator", "intercept_lattice"}:
        intercept.update(value="4/1", display="4.000000")
        if case == "slope_numerator":
            slope.update(value="2000000000000000/1", display="2000000000000000.000000")
        elif case == "slope_denominator":
            slope.update(value="1/2000000000000000", display="0.000000")
            warnings.append("ROUNDED_TO_ZERO")
        else:
            slope.update(value="1/2", display="0.500000")
            intercept.update(value="39999999/10000000")
    if case == "duplicate_warning":
        warnings.extend(["NARROW_RANGE"] * 2)
    if case == "duplicate_extrapolation":
        warnings.extend(["INTERCEPT_EXTRAPOLATION"] * 2)
    if case == "unit_mixed":
        e["unit"] = intercept["unit"] = "mixed"
        slope["unit"] = "mixed/s"
    if case == "unit_long":
        e["unit"] = intercept["unit"] = "m" * 33
        slope["unit"] = "m" * 33 + "/s"
    for label, unit in {
        "unit_role": "kg/s",
        "unit_order": "m/s/kg",
        "unit_absolute": "m/K",
        "unit_unbalanced": "m/(s",
        "unit_power": "m/s^0",
        "rate": "m/(s/kg)",
        "temperature": "m/deltaK",
        "ratio": "1",
    }.items():
        if case == label:
            slope["unit"] = unit


def bodies(case, run):
    # Matching the hash of supplied bytes is necessary but not sufficient.
    counts = dict(total=7, selected=6, used=5)
    slope = dict(value="2/1", display="2.000000", unit="m/s")
    estimate = dict(
        n=5,
        slope=slope,
        intercept=dict(value="0/1", display="0.000000", unit="m"),
        mean="4/1",
        sum="20/1",
        unit="m",
        r2="1/1",
        sse="0/1",
    )
    obj = dict(
        run=run,
        method=method,
        counts=counts,
        estimates=estimate,
        warnings=["MISSING_PAIR", "SMALL_N", "PERFECT_FIT"],
        reproducible=False,
    )
    problems = {
        "mismatch": lambda: obj.update(run=a if run == b else b),
        "warnings": lambda: obj.update(warnings=["SMALL_N"]),
        "secret": lambda: slope.update(unit=token),
        "nested": lambda: obj.update(counts={"unexpected": token}),
        "disclosure": lambda: obj.update(records=[2, 3]),
        "labels": lambda: estimate.update(group=token),
        "boolean": lambda: counts.update(total=True),
        "count": lambda: counts.update(used=4),
        "selection": lambda: counts.update(selected=8),
        "limit": lambda: counts.update(total=50001),
        "decimal": lambda: estimate.update(sum=20.0),
        "mean": lambda: estimate.update(mean="3/1"),
        "residual": lambda: estimate.update(sse="-1/1"),
        "fraction": lambda: slope.update(value="4/2"),
        "bad_number": lambda: slope.update(value="1e8"),
        "width": lambda: slope.update(value="9" * 129 + "/1"),
        "rounding": lambda: slope.update(display="2.000001"),
        "units": lambda: estimate["intercept"].update(unit="cm"),
        "negative": lambda: estimate.update(r2="-1/2"),
        "missing": lambda: estimate.pop("r2"),
        "undefined": lambda: estimate.update(r2=None),
        "replayable": lambda: obj.update(reproducible=True),
    }
    if case in problems:
        problems[case]()
    line_case(obj, case)
    data = encode(obj)
    if case == "duplicate":
        data = b'{"run":"ignored",' + data[1:]
    if case == "depth":
        data = b"[" * 1500 + b"]" * 1500
    if case == "oversize":
        data = data.ljust(65537)
    part = dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), label="result.json")
    manifest = dict(format="litecompute@1", mode="receipt", audience="lab", parts=[part])
    if case == "audience":
        manifest["audience"] = "different"
    if case == "files":
        manifest["parts"].append(part)
    if case == "digest":
        part["sha256"] = "0" * 64
    if case == "length":
        part["bytes"] += 1
    if case == "other":
        manifest["extra"] = "unknown"
    return manifest, data


class Local(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        state = self.server
        state.calls.append(self.path)
        case = state.case
        status = 200
        content = "application/json"
        state.export = getattr(state, "export", "")
        tag = None
        data = b"{}"
        if self.path == "/api/v1/methods/" + method:
            data = encode(dict(id=method, available="yes" if case == "method" else True))
            if case == "redirect":
                status = 302
            if case == "denied":
                status, data = 403, token.encode()
            if case == "encoding":
                content = "text/plain"
        elif self.path == "/api/v1/exports/" + state.export + "/parts/result.json":
            data = state.data
            content = "application/octet-stream"
        else:
            for run in (a, b):
                path = "/api/v1/runs/" + run + "/exports"
                if self.path == path + "/preview":
                    manifest, state.data = bodies(case if run == b else "", run)
                    state.manifest = manifest
                    data = encode(manifest)
                    tag = '"' + "0" * 64 + '"' if case != "tag" else "unquoted"
                    break
                if self.path == path:
                    status = 201
                    state.export = export if run == a or case == "reuse" else "D" * 26
                    if case == "substitution":
                        state.manifest["parts"][0]["bytes"] += 1
                    data = encode(
                        dict(id=state.export, run=b if case == "swap" else run, manifest=state.manifest)
                    )
                    break
            else:
                status = 404
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/forbidden")
        if tag:
            self.send_header("ETag", tag)
        self.send_header("Content-Type", content)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        self.rfile.read(int(self.headers["Content-Length"]))
        self.do_GET()


def positive_moments():
    # Independent pair-difference formula. All values are in millionths.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "examples"))
    from receipt_client import check_moments

    m = 999_999_999_999_999
    triples = [t for t in product((-1, 0, 1), repeat=3) if len(set(t)) > 1]
    high = [(m - 1, m, m), (-m, 0, m), (m, -m, -m + 1), (-m, -m + 1, -m)]
    tested = 0
    for xs in triples + high:
        pairs = list(combinations(range(len(xs)), 2))
        xx = sum((xs[i] - xs[j]) ** 2 for i, j in pairs)
        for ys in list(product((-1, 0, 1), repeat=3)) + high:
            xy = sum((xs[i] - xs[j]) * (ys[i] - ys[j]) for i, j in pairs)
            slope = Fraction(xy, xx)
            adjusted = [y - slope * x for x, y in zip(xs, ys, strict=True)]
            offset = sum(adjusted) / 3
            mean = Fraction(sum(ys), 3)
            residual = sum((t - offset) ** 2 for t in adjusted)
            variation = sum((y - mean) ** 2 for y in ys)
            r2 = 1 - residual / variation if variation else None
            check_moments(3, mean / 10**6, offset / 10**6, slope, residual / 10**12, r2)
            tested += 1
    assert tested == 868
    print(tested, "exact three-point fits accepted")


def run():
    positive_moments()
    with HTTPServer(("127.0.0.1", 0), Local) as server:
        server.case, server.calls = "", []
        spec = dict(api="v1", token=token, original=a, replay=b, port=server.server_port)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05})
        thread.start()
        try:
            for fault in (dict(original=b), dict(port=True), dict(query="external"), dict(api="v2")):
                read(dict(spec, **fault), False)
                assert not server.calls
            summary = read(spec)
            assert summary["sameSummary"] and summary["coreSHA256"] == vectors["core"][0]
            assert len(server.calls) == 7
            for case, value, unit in (
                ("constant", "0", "m/s"),
                ("flat", "0", "m/s"),
                ("rate", "2", "m/(s/kg)"),
                ("temperature", "2", "m/deltaK"),
                ("ratio", "2", "1"),
            ):
                server.case = case
                other = read(spec)
                assert not other["sameSummary"] and other["comparisonSlope"] == value
                assert other["comparisonUnit"] == unit
                assert (other["coreSHA256"] == other["comparisonSHA256"]) is (value == "2")
            cases = (
                "method redirect denied encoding tag substitution swap reuse mismatch warnings secret nested "
                "disclosure labels boolean count selection limit decimal mean residual fraction bad_number width "
                "rounding units negative missing undefined replayable duplicate depth oversize audience files "
                "digest length other zero_with_r2 nonzero_at_zero_r2 constant_intercept fractional_sum "
                "fractional_x too_large sum_of_squares sum_parity x_squares cross_product unit_role unit_order "
                "unit_absolute unit_mixed unit_unbalanced unit_power unit_long duplicate_warning "
                "duplicate_extrapolation slope_numerator slope_denominator intercept_lattice"
            ).split()
            for name in cases:
                server.calls = []
                server.case = name
                read(spec, False)
                assert server.calls and "/forbidden" not in server.calls
                if name in {"method", "redirect", "denied", "encoding"}:
                    assert len(server.calls) == 1
                if name in {"oversize", "audience", "files", "other"}:
                    assert len(server.calls) == 5
        finally:
            server.shutdown()
            thread.join()
    print("Four local refusals,", len(cases), "response faults and independent Motion digest checked")


if __name__ == "__main__":
    run()
