"""Offline responses an external receipt reader must refuse, even with valid checksums."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from consumer import read
from motion import vectors

token = "Q" * 52
a, b, export = "A" * 26, "B" * 26, "C" * 26
method = "ols1@1.0.0"


def encode(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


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


def run():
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
            cases = (
                "method redirect denied encoding tag substitution swap reuse mismatch warnings secret nested "
                "disclosure labels boolean count selection limit decimal mean residual fraction bad_number width "
                "rounding units negative missing undefined replayable duplicate depth oversize audience files "
                "digest length other"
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
