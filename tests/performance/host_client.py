"""A loopback-only synthetic client in the service's denied-egress namespace."""

# SPDX-License-Identifier: Apache-2.0
import concurrent.futures
import http.client
import json
import sys
import time
import uuid
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / folder) for folder in ("contract", "science")]
import factorial_tails
import models
import motion
from client import Client, sha
from comparisons import close, references, welch
from study_dispatch import capture
from transform import assay, assay_schema, clean

host = "127.0.0.1:8761"
origin = "https://study.example.test"
headers = {"Host": "study.example.test", "Origin": origin, "X-Forwarded-Proto": "https"}
now = time.monotonic


def web(path, h=headers):
    c = http.client.HTTPConnection(host, timeout=4)
    c.request("GET", path, headers=h)
    r = c.getresponse()
    r.read()
    c.close()
    return r.status


def access(code):
    assert web("/healthz") == web("/readyz", {"Host": "healthcheck.railway.app"}) == 200
    assert web("/", {"Host": "healthcheck.railway.app"}) == 403
    assert web("/api/v1/session") == 401
    assert web("/api/v1/session", dict(headers, Host="foreign.invalid")) == 403
    assert web("/api/v1/session", dict(headers, Origin="https://foreign.invalid")) == 403
    assert web("/", {"Host": "study.example.test"}) == 403
    a = Client(host)
    a.headers = dict(headers)
    result, h = a.call("POST", "/session", dict(code=code))
    cookie = h["Set-Cookie"]
    assert all(part in cookie for part in ["HttpOnly", "Secure", "SameSite=Strict"])
    a.headers["Cookie"] = cookie.split(";")[0]
    a.post("/storage/cleanup/preview", {}, expected=401)
    a.headers["X-CSRF-Token"] = result["csrf"]
    assert a.get("/session")["profile"] == "small"
    status = a.get("/settings/providers")
    assert status["usage"]["metadata"] == status["usage"]["transfers"] == 0
    assert status["connected"] is False
    return a


def check(c, items, replay=False):
    timings = {}
    for name in ["A", "B", "C"]:
        start = now()
        v = c.get("/versions/" + items[name]["version"])
        r = c.get("/runs/" + items[name]["run"])
        assert r["result"]["hashes"] == items[name]["hashes"]
        observe = name == "A" or "numerics" in items[name]
        if observe:
            assert capture(name, r) == items[name].get("numerics")
        if replay:
            fresh = c.replay(v, c.export(r))
            assert fresh["result"]["hashes"] == r["result"]["hashes"]
            if observe:
                assert capture(name, fresh) == items[name].get("numerics")
        timings[name] = round(now() - start, 5)
    return timings


def migrated(c, items, *, inspect_layers=None):
    """Changing code may change its identifier. All data and result hashes must survive."""

    def replay(run):
        path = "/runs/" + run["id"] + "/replays"
        _, h = c.call("POST", path + "/preview")
        out = c.wait(c.post(path, {}, match=h["ETag"]))
        assert out["verification"]["cache"] is False
        return out

    regression = items["C"]["regression"]
    assert regression in {"linear@1.0.2", models.recipe["method"]}
    same_methods = regression == models.recipe["method"]
    evidence = {}
    for case in ("A", "B", "C"):
        start = now()
        r = c.get("/runs/" + items[case]["run"])
        before = items[case]["hashes"]
        assert r["result"]["hashes"] == before
        # Recheck the two frozen recipes before requesting their replacements.
        # No automatic substitution is allowed in either replay route.
        replaced = case in ("B", "C") and not same_methods
        if replaced:
            recipe, earlier = (welch, "welch@1.0.1") if case == "B" else (models.recipe, "linear@1.0.2")
            assert r["recipe"] == dict(recipe, method=earlier)
            denied = c.post("/runs/" + r["id"] + "/replays/preview", expected=422)
            assert denied["error"]["code"] == "BLOCKED"
            v = c.get("/versions/" + items[case]["version"])
            c.replay(v, c.export(r), bad="BLOCKED")
            revised = c.fit(v, recipe)
            assert revised["id"] != r["id"] and revised["recipe"] == recipe
            if case == "B":
                for run in (r, revised):
                    assay_result(run)
                assert revised["result"]["estimates"]["df"] == 5
            else:
                labels = factorial_tails.compare_upgrade(
                    r["result"]["estimates"], revised["result"]["estimates"]
                )
            assert c.get("/runs/" + r["id"]) == r
            fresh = replay(revised)
        else:
            assert r["recipe"] == {"A": motion.recipe, "B": welch, "C": models.recipe}[case]
            fresh = replay(r)
        after = fresh["result"]["hashes"]
        assert before.keys() == after.keys()
        assert fresh["result"]["estimates"] == (revised if replaced else r)["result"]["estimates"]
        prior = r["environment"]["implementations"]
        active = fresh["environment"]["implementations"]
        stages = {} if case == "A" else {"parser": "parser", "analysis": "method"}
        if case == "B":
            stages["transform"] = "transform"
        changes = {field for stage, field in stages.items() if prior[stage] != active[stage]}
        expected = changes | ({"recipe"} if replaced else set())
        if replaced and case == "B":
            # The earlier Welch denominator rounded to 4.999999999999999.
            # This fixture has an exact df of 5. Both agree with R to tolerance.
            assert r["result"]["estimates"]["df"] < 5
            expected.update({"core", "estimates", "summary"})
        elif replaced and case == "C":
            # The text for three unrepresentable probabilities is more precise.
            # Their logarithms and every other field must be unchanged.
            expected.update({"core", "estimates"})
        if inspect_layers is not None:
            assert same_methods
            inspect_layers(case, r, fresh)
        different = {k for k in before if before[k] != after[k]}
        assert expected == different, (case, expected, different)
        report = fresh["verification"]
        delta = changes - {"method"} if replaced else changes
        assert set(report["differences"]) - {"environment"} == delta
        assert report["state"] == ("different" if delta else "exact match")
        repeated = replay(fresh)
        assert repeated["verification"]["state"] == "exact match"
        assert after == repeated["result"]["hashes"]
        evidence[case] = {"changedImplementations": sorted(changes), "seconds": round(now() - start, 5)}
        if same_methods:
            # Across builds with the same API recipes, pin the ordering as
            # well as the exact content digests. No outcome may drift.
            assert len(before) == 27 and fresh["recipe"] == r["recipe"]
            sequence = [name for name in ("parser", "transform", "method") if name in changes] + [
                "environment"
            ]
            assert (
                report["environmentChanged"]
                and report["differences"] == sequence
                and report["first"] == sequence[0]
            )
            assert (
                repeated["verification"]["differences"] == [] and repeated["verification"]["first"] == ""
            )
            assert c.get("/runs/" + r["id"]) == r
            evidence[case].update(
                first=sequence[0],
                differences=sequence,
                retained=len(before) - len(changes),
                repeat="exact match",
            )
        if replaced:
            evidence[case]["reviewedReplacement"] = True
            evidence[case]["differentHashes"] = sorted(different)
            if case == "C":
                evidence[case]["tailLabels"] = labels
    return evidence


def assay_result(run):
    assert run["result"]["counts"] == dict(total=10, selected=9, used=7)
    e = run["result"]["estimates"]
    assert e["estimate"] == 2 and e["direction"] == "B minus A" and e["unit"] == "mg/L"
    close([e["statistic"], e["df"], e["se"], e["p"], *e["interval"]], references["welch"])


def primary(c, historical=False, *, observe=False):
    items = {}

    def record(k, v, r, start, fit):
        items[k] = dict(
            run=r["id"],
            version=v["id"],
            hashes=r["result"]["hashes"],
            elapsed=round(now() - start, 5),
            fit=round(now() - fit, 5),
        )
        if observe:
            observation = capture(k, r)
            if observation is not None:
                items[k]["numerics"] = observation

    start = now()
    a = c.upload(c.dataset("Motion"), motion.raw, motion.schema)
    fit = now()
    r = c.fit(a, motion.recipe)
    motion.check(a, r, 0)
    record("A", a, r, start, fit)
    start = now()
    b = c.upload(c.dataset("Assay"), assay, assay_schema())
    b = c.transform(b, clean)
    fit = now()
    r = c.fit(b, dict(welch, method="welch@1.0.1") if historical else welch)
    assay_result(r)
    record("B", b, r, start, fit)
    raw = "".join(models.factorial()).encode()
    assert sha(raw) == "84f62681ec79d040beb414578fcc10311ead966ba3994a5d1d8985b7fc053162"
    start = now()
    v = c.upload(c.dataset("Factorial"), raw, models.schema)
    fit = now()
    regression = dict(models.recipe, method="linear@1.0.2") if historical else models.recipe
    r = c.fit(v, regression)
    e = r["result"]["estimates"]
    assert r["result"]["counts"]["used"] == 120000
    close([x["estimate"] for x in e["coefficients"]] + [e["r2"]], [10, 2, -3, 13 / 14])
    factorial_tails.compare_fit(e, historical=historical)
    record("C", v, r, start, fit)
    items["C"]["regression"] = regression["method"]
    return items


def boundaries(c):
    # Seven effects plus intercept gives exactly one million design cells.
    p = [f"v{k}" for k in range(8)]
    schema = dict(
        format="csv",
        columns=models.schema["columns"]
        + [{"id": k, "name": k, "type": "int64", "unit": "1"} for k in p],
    )
    raw = bytearray(("sample,x,z,y," + ",".join(p) + "\n").encode())
    for i in range(125001):
        x, z, e = [1 if i & (1 << b) else -1 for b in (2, 1, 0)]
        values = [i + 1, x, z, 10 + 2 * x - 3 * z + e] + [1 if i & (1 << b) else -1 for b in range(3, 11)]
        raw.extend((",".join(map(str, values)) + "\n").encode())
    v = c.upload(c.dataset("Boundary"), bytes(raw), schema)
    path = "/versions/" + v["id"] + "/preview"

    def refuse(receipt, code):
        assert c.post(path, receipt, expected=422)["error"]["code"] == code

    refuse(models.recipe, "DESIGN_LIMIT")
    exact = dict(
        models.recipe,
        where=[dict(column="sample", op="ne", value="125001")],
        predictors=["x", "z", *p[:5]],
    )
    accepted = c.fit(v, exact)
    assert accepted["result"]["counts"]["used"] == 125000
    close([x["estimate"] for x in accepted["result"]["estimates"]["coefficients"]][:3], [10, 2, -3])
    refuse(dict(exact, predictors=["x", "z", *p[:6]]), "DESIGN_LIMIT")
    refuse(dict(exact, predictors=["x"] * 32), "WIDTH")
    # Test source-width admission separately from the encoded design.
    for width in (128, 129):
        names = ["v%d" % n for n in range(width)]
        data = (",".join(names) + "\n" + ",".join(["1"] * width) + "\n").encode()
        spec = dict(format="csv", columns=[dict(name=k, id=k, type="int64", unit="1") for k in names])
        d = c.dataset("Wide")
        if width == 128:
            assert len(c.upload(d, data, spec)["table"]["schema"]["columns"]) == 128
        else:
            u = c.post("/datasets/" + d + "/drafts", data)
            c.call("PUT", "/drafts/" + u["id"] + "/schema", spec, expected=422)
    return {"designRows": 125000, "cells": 1000000, "sourceWidth": 128}


def overload(c, items, crash):
    path = "/versions/" + items["C"]["version"]
    method = items["C"]["regression"]
    assert method in {models.recipe["method"], "linear@1.0.2"}
    regression = dict(models.recipe, method=method)
    _, h = c.call("POST", path + "/preview", regression)

    def submit(key=None, expected=202):
        return c.post(path + "/jobs", regression, match=h["ETag"], key=key, expected=expected)

    key = uuid.uuid4().hex
    with concurrent.futures.ThreadPoolExecutor(20) as pool:
        jobs = list(pool.map(lambda _: submit(key)["id"], range(20)))
    assert len(set(jobs)) == 1
    queued = [submit()["id"] for _ in range(4)]
    assert submit(expected=429)["error"]["code"] == "CAPACITY"
    q = c.get("/storage")["queue"]
    assert q["active"] == 1 and q["queued"] == 4 and q["slotsUsed"] == 1, q
    if crash:
        return dict(active=jobs[0], pending=queued)
    for j in queued:
        assert c.post("/jobs/" + j + "/cancel")["state"] == "cancelled"
    start = now()
    ack = c.post("/jobs/" + jobs[0] + "/cancel")
    latency = now() - start
    assert ack["state"] in ("cancelling", "cancelled")
    while now() - start < 2:
        if (
            c.get("/jobs/" + jobs[0])["state"] == "cancelled"
            and c.get("/storage")["queue"]["active"] == 0
        ):
            break
        time.sleep(0.01)
    elapsed = now() - start
    assert elapsed < 2 and latency < 1
    for j in [jobs[0], *queued]:
        current = c.post("/jobs/" + j + "/cancel")
        assert current["state"] == "cancelled" and not current.get("run")
    assert c.get("/storage")["usage"]["scratch"] == 0
    return dict(ack=round(latency, 5), stopped=round(elapsed, 5), duplicates=20, capacity=q)


def main(request):
    step = request["step"]
    if step == "ready":
        deadline = now() + 15
        while now() < deadline:
            try:
                if web("/readyz") == 200:
                    return {"ready": True}
            except OSError:
                pass
            time.sleep(0.05)
        raise TimeoutError("readiness")
    c = access(request["code"])
    prior = request.get("prior", {})
    if step == "provider-balance":
        return {"offline": True}  # access() already asserts no requests or transfers.
    if step == "benchmark":
        from workloads import evaluate

        return evaluate(c, prior, "/app/litecompute")
    if step == "primary":
        return {
            "items": primary(c, historical=prior["historical"], observe=True),
            "storage": c.get("/storage"),
        }
    if step == "boundaries":
        return boundaries(c)
    if step == "dimensions":
        from width import verify_vectors, verify_width

        verify_width(c)
        verify_vectors(c)
        return dict(designColumns=32, matrixColumns=16, vectorRows=150000, vectorCells=1000000)
    if step == "overload":
        return overload(c, prior, False)
    if step == "interrupt":
        return overload(c, prior, True)
    if step == "recovered":
        job = c.get("/jobs/" + prior["active"])
        assert job["state"] == "failed" and job["error"]["code"] == "INTERRUPTED" and not job.get("run")
        return {"revalidated": len([c.wait({"id": j}) for j in prior["pending"]])}
    if step == "withdraw":
        c.post("/datasets/" + prior["dataset"] + "/revoke")
        c.get("/versions/" + prior["version"], expected=404)
        return {"revoked": True}
    if step == "spare":
        d = c.dataset("Withdrawal")
        v = c.upload(d, motion.raw, motion.schema)
        return {"dataset": d, "version": v["id"]}
    if step == "rollback":
        c.get("/versions/" + prior["spare"]["version"], expected=404)
        c.get("/session")
        return {"replay": check(c, prior["items"], True), "storage": c.get("/storage")}
    if step == "migrated":
        return migrated(c, prior)
    if step == "verify":
        return {"readback": check(c, prior), "storage": c.get("/storage")}
    raise ValueError("unknown operation")


if __name__ == "__main__":
    print(json.dumps(main(json.load(sys.stdin))))
