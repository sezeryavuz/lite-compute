"""Exercise every documented operation against a real service with a synthetic transport."""

# SPDX-License-Identifier: Apache-2.0
import json
import re
import tempfile
import time
import uuid
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import evaluation_examples
import jsonschema_rs
import validation
from client import Client, rights, service, sha
from comparisons import welch
from motion import check, raw, recipe, schema
from transform import assay, assay_schema, clean

doc = json.loads((Path(__file__).resolve().parents[2] / "web/openapi.json").read_bytes())
routes = [
    (method.upper(), re.compile(re.sub(r"\{[a-z]+\}", "([^/]+)", route)), info)
    for route, methods in doc["paths"].items()
    for method, info in methods.items()
]
seen = set()


def resolve(item):
    if "$ref" not in item:
        return item
    _, _, section, name = item["$ref"].split("/")
    return doc["components"][section][name]


@lru_cache(maxsize=192)
def compile_rule(text):
    return jsonschema_rs.Draft202012Validator(
        {"components": doc["components"], **json.loads(text)}, offline=True, mask="hidden"
    )


def validate(operation, where, rule, data):
    errors = compile_rule(json.dumps(rule)).iter_errors(data)
    failure = next(iter(errors), None)
    if failure is not None:
        # Never render the offending instance, header value or error body.
        raise AssertionError((operation, where, str(failure.schema_path)))


class Checked(Client):
    def call(self, method, path, value=None, match=None, expected=None, key=None, raw=False):
        url = urlsplit(path)
        ((operation, args),) = [
            (info, m.groups())
            for verb, pattern, info in routes
            if verb == method and (m := pattern.fullmatch(url.path))
        ]
        name = operation["operationId"]
        codes = [code for code in operation["responses"] if code.startswith("2")]
        status = str(expected or codes[0])
        output = resolve(operation["responses"][status])
        if status in codes:
            parameters = [resolve(entry) for entry in operation.get("parameters", [])]
            for argument, spec in zip(args, [p for p in parameters if p["in"] == "path"], strict=True):
                validate(name, "path", spec["schema"], argument)
            query = parse_qs(url.query)
            fields = {p["name"]: p for p in parameters if p["in"] == "query"}
            for k, items in query.items():
                rule = fields[k]["schema"]
                validate(
                    name, "query", rule, int(items[0]) if rule.get("type") == "integer" else items[0]
                )
            request = operation.get("requestBody")
            if request and (value is not None or request["required"]):
                (entry,) = request["content"].values()
                if isinstance(value, bytes):
                    assert "application/octet-stream" in request["content"]
                else:
                    validate(name, "request", entry["schema"], value)
            for param in parameters:
                if param["in"] == "header" and param["name"] == "If-Match" and param["required"]:
                    assert match and match.startswith('"') and match.endswith('"')
        data, headers = super().call(method, path, value, match, int(status), key, raw)
        assert "no-store" in headers["Cache-Control"]
        media = headers.get_content_type()
        if "content" in output:
            rule = output["content"][media]["schema"]
            if media == "application/json":
                validate(name, "response", rule, json.loads(data) if raw else data)
            else:
                assert isinstance(data, bytes)
        if status in codes:
            if "ETag" in output.get("headers", {}):
                assert re.fullmatch(r'"[a-f0-9]{64}"', headers.get("ETag", "")), name
            if "Location" in output.get("headers", {}):
                assert headers["Location"].startswith("/api/v1/")
            seen.add(name)
        return data, headers


def annotation_contract(c):
    from interpretation import check_copies, clock_schema, clock_source, clock_steps

    step = compile_rule(json.dumps(doc["components"]["schemas"]["Step"]))
    copied = dict(clock_steps[1], annotationRule="field-annotations@1")
    instant = dict(clock_steps[0], annotationRule="field-annotations@1")
    assert step.is_valid(copied) and step.is_valid(instant)
    for bad in [
        dict(instant, type="date", format="YYYY-MM-DD"),
        dict(instant, annotationRule="stale"),
        dict(copied, annotationRule=False),
        dict(copied, expr=dict(literal="stamp", type="text")),
        dict(copied, expr=dict(prefix=[dict(literal="stamp", type="text")])),
        dict(copied, expr=dict(prefix=[dict(op="abs"), dict(column="dist")])),
    ]:
        assert not step.is_valid(bad)
    raw = c.upload(c.dataset("Time offsets and source notes"), clock_source, clock_schema)
    w = c.transform(raw, clock_steps)
    prepared = c.transform(raw, w["transform"]["steps"])
    run = check_copies(c, prepared)
    assert c.replay(prepared, c.export(run))["verification"]["state"] == "exact match"
    print(
        "Field notes on preview, pinned submission, profile, export and replay checked. Six malformed rules rejected"
    )


def operations(c):
    assert c.get("/openapi.json") == doc
    assert c.get("/session")["owner"]
    annotation_contract(c)
    assert c.get("/methods/" + recipe["method"])["available"]
    methods = c.get("/methods?limit=200")["items"]
    assert {m["id"] for m in methods} == {
        resolve(item)["properties"]["method"]["const"]
        for item in doc["components"]["schemas"]["Recipe"]["oneOf"]
    }
    for method in methods:
        link, fragment = method["schema"].split("#")
        assert link == "/api/v1/openapi.json"
        rule = resolve({"$ref": "#" + fragment})
        assert rule["properties"]["method"]["const"] == method["id"]
        assert set(rule["required"]) - {"method", "floatReview"} == set(method["required"])
        assert method["design"] in method["designs"]
        assert method["id"] not in method["retired"]
        assert method["question"].endswith("?") and method["samplingUnit"]
        assert method["limits"]["deadlineSeconds"] > 0
        for filename in method["references"]:
            assert filename.startswith("tests/") and ".." not in filename
            assert (Path(__file__).resolve().parents[2] / filename).is_file(), (method["id"], filename)
        if method["status"] == "withheld":
            assert not method["available"] and method["blocked"]
    assert c.get("/methods?q=unlisted_method")["items"] == []
    assert [m["id"] for m in c.get("/methods?q=half%20credit")["items"]] == ["mann_whitney@1.0.1"]
    assert c.get("/methods/pearson@1.0.4")["designs"] == ["descriptive", "independent"]
    c.get("/datasets?limit=1&offset=0")
    d = c.dataset("Local study")
    u = c.post("/datasets/" + d + "/drafts", raw)
    p = "/drafts/" + u["id"]
    c.get(p)
    inspection = c.post(p + "/inspect", dict(format=schema["format"]))
    assert inspection["validated"] is False
    _, h = c.call("PUT", p + "/schema", schema)
    listing = c.get("/datasets/" + d + "/drafts?limit=2")
    assert listing["items"][0]["state"] == "succeeded"
    job, _ = validation.submit(c, u, schema)
    reviewed, h = validation.wait_for(c, job, "succeeded")
    assert validation.cancel(c, job) == reviewed
    v = c.post("/datasets/" + d + "/versions", dict(draft=u["id"]), match=h["ETag"])
    c.get("/datasets/" + d + "/versions")
    entry = c.get("/datasets/" + d + "/versions?view=summary")["items"][0]
    assert entry["original"] and not entry["prepared"] and entry["id"] == v["id"]
    assert "table" not in entry
    c.get("/versions/" + v["id"])
    c.get("/versions/" + v["id"] + "/records?limit=2&offset=1")
    r = c.fit(v, recipe)
    check(v, r, 0)
    env = r["environment"]
    lock = {"linux": "sqlite-linux.txt", "darwin": "sqlite-darwin-arm64.txt"}[env["os"]]
    observed = (Path(__file__).resolve().parents[2] / "packaging" / lock).read_bytes()
    label, *options = observed.decode().splitlines()
    source, version = label.rsplit(" ", 1)
    assert env["sqlite"] == version + " " + source
    assert env["sqliteBuild"] == dict(
        driver="modernc.org/sqlite v1.64.0", options=options, sha256=sha(observed)
    )
    base = "/runs/" + r["id"]
    c.get(base + "/diagnostics?limit=5")
    checked = c.get(base + "/diagnostics?view=page&offset=1&limit=2")
    assert checked["items"] == r["result"]["diagnostics"][1:3] and checked["nextOffset"] == 3
    rule = compile_rule(json.dumps(doc["components"]["schemas"]["DiagnosticPage"]))
    assert rule.is_valid(checked)
    for bad in (
        {k: v for k, v in checked.items() if k != "run"},
        {k: v for k, v in checked.items() if k != "pageSha256"},
        dict(checked, sha256="bad"),
        dict(checked, pageSha256="A" * 64),
        dict(checked, version="short"),
        dict(checked, method=""),
        dict(checked, offset=-1),
        dict(checked, limit=201),
        dict(checked, total=0.5),
        dict(checked, nextOffset=0),
        dict(checked, items=[None]),
        dict(checked, items=[{}] * 201),
        dict(checked, extra=False),
    ):
        assert not rule.is_valid(bad)
    print("Thirteen invalid diagnostic page shapes rejected by the public contract")
    overview = c.get(base + "/diagnostics/overview")
    assert overview["count"] == 5 and overview["peakResidual"]["ties"] == 5
    assert overview["sha256"] == r["result"]["hashes"]["diagnostics"]
    assert c.get(base + "/membership?kind=missing")["items"] == [6]
    c.get("/runs?dataset=" + d)
    c.get("/jobs?version=" + v["id"])
    c.post("/jobs/" + r["job"] + "/cancel")
    bundle = c.export(r)
    files, sums = bundle
    request = dict(
        manifest=json.loads(files["manifest.json"]),
        reference=json.loads(files["result.json"]),
        environment=json.loads(files["environment.json"]),
        plan=json.loads(files["recipe.json"]),
        checksums=sums,
    )
    c.post("/replays/inspect", request)
    fresh = c.replay(v, bundle)
    c.get(base + "/compare?with=" + fresh["id"])
    correction = c.fit(c.upload(d, raw.replace(b"4,8", b"4,9"), schema, v["id"]), recipe)
    assert c.get(base + "/compare?with=" + correction["id"])["rowChanges"]["changed"] == 1
    for mode in ("full", "recipe", "receipt"):
        content, sums = c.export(r, mode)
        intent = dict(mode=mode, audience="lab")
        _, h = c.call("POST", base + "/exports/preview", intent)
        approved = c.post(base + "/exports", intent, match=h["ETag"])
        stream, headers = c.call("GET", "/exports/" + approved["id"] + "/bundle", raw=True)
        content["checksums.sha256"] = sums.encode()
        expected = b"".join(f"{k} {len(b)}\n".encode() + b for k, b in content.items())
        assert stream == expected and int(headers["Content-Length"]) == len(expected)
        assert headers["Content-Disposition"] == f'attachment; filename="{mode}.lcr"'
    _, h = c.call("POST", base + "/replays/preview")
    c.wait(c.post(base + "/replays", {}, match=h["ETag"]))
    spec = dict(grants=["run:read"], datasets=[d], expires=int(time.time()) + 120)
    grant = c.post("/clients", spec)
    c.get("/clients")
    reader = Checked(c.host, bearer=grant["token"])
    reader.get("/openapi.json", expected=403)
    assert reader.get(base)["reproducible"] is False
    reader_info = reader.get("/session")
    assert reader_info["api"] == "v1" and reader_info["client"] == grant["client"]
    assert "readers" not in reader_info
    budget = dict(requests=3, jobs=0, uploadBytes=0, recurring=False)
    bounded = c.post("/clients", dict(spec, grants=["methods:read"], budget=budget))
    scoped = Checked(c.host, bearer=bounded["token"])
    assert scoped.get("/session")["readers"] == ["csv@1.0.0", "csv", "tsv", "json", "jsonl", "parquet"]
    assert scoped.get("/methods?limit=1")["items"][0]["resultSchema"].endswith("/Result")
    assert scoped.get("/session")["client"]["usage"]["requests"] == 1
    c.call("DELETE", "/clients/" + bounded["client"]["id"])
    c.call("DELETE", "/clients/" + grant["client"]["id"])
    reader.get(base, expected=401)
    second = c.upload(c.dataset("Independent specimens"), assay, assay_schema())
    table = c.transform(second, clean)
    c.get("/versions/" + table["id"] + "/records")
    assert c.get("/versions/" + table["id"] + "/changes?step=2&kind=changed")["items"] == [5]
    assert c.fit(table, welch)["result"]["estimates"]["df"] > 4.99
    _, (earlier, later) = evaluation_examples.gaps(c)
    differences = c.get("/runs/" + earlier["id"] + "/diagnostics/changes?with=" + later["id"])
    assert [item["record"] for item in differences["items"]] == [2, 3, 4]
    c.get("/storage")
    state, h = c.call("POST", "/storage/cleanup/preview")
    c.post("/storage/cleanup", dict(revision=state["revision"]), match=h["ETag"])
    c.post("/datasets/" + d + "/revoke")
    c.get(base, expected=404)
    path = "/datasets/" + second["dataset"]
    review, h = c.call("GET", path + "/deletion-preview")
    c.call(
        "DELETE",
        path,
        dict(confirmation="delete dataset and dependent records", revision=review["revision"]),
        match=h["ETag"],
    )


def altered_provider_replies(test, preview, page):
    record = page["results"][0]
    file = record["files"][0]
    attempts = 0

    def refuse(name, actual, *variants):
        nonlocal attempts
        rule = compile_rule(json.dumps(doc["components"]["schemas"][name]))
        assert rule.is_valid(actual), name
        for changed in variants:
            assert not rule.is_valid(changed), (name, attempts)
            attempts += 1

    refuse(
        "Reachable",
        test,
        dict(test, reachable=False),
        dict(test, credentialVerified=True),
        {k: v for k, v in test.items() if k != "budget"},
    )
    refuse(
        "NetworkPreview",
        preview,
        *(
            {k: v for k, v in preview.items() if k != field}
            for field in ("path", "contactIncluded", "earliestMs")
        ),
        dict(preview, action=dict(preview["action"], contact="example@example.invalid")),
        dict(preview, metadataAttempts=2),
        dict(preview, fileTransfers=2),
        dict(preview, searchRemaining=5),
        dict(preview, deadlineSeconds=0),
        dict(preview, capacity=dict(preview["capacity"], metadata={})),
    )
    refuse(
        "SearchPage",
        page,
        dict(page, page=0),
        dict(page, nextPage=101),
        dict(page, searchId="x"),
        dict(page, providerRemaining="unlimited"),
        dict(page, cacheAgeSeconds=1),
        dict(page, link="external"),
    )
    refuse(
        "Record",
        record,
        {k: v for k, v in record.items() if k != "license"},
        dict(record, license=""),
        dict(record, recordId="001"),
        dict(record, versionDoi="unverified"),
        dict(record, title="a@b"),
        dict(record, title="hidden\u0000"),
        dict(record, files=[]),
        dict(record, files=[file, file]),
        dict(record, files=[dict(file, key=f"t{i}.csv") for i in range(101)]),
    )
    refuse(
        "RemoteFile",
        file,
        dict(file, key="../sample.csv"),
        dict(file, key="a.pdf"),
        dict(file, size=0),
        dict(file, size=128 * 2**20 + 1),
        dict(file, checksum="md5:0"),
    )
    print(attempts, "invalid provider response shapes rejected by the public contract")


def simulated(c):
    settings = "/settings/providers"
    prefix = settings + "/zenodo"
    provider = "/providers/zenodo"
    local, headers = c.call("GET", settings)
    assert local["simulated"] and not local["connected"]
    c.call("PUT", prefix + "/limits", local["requested"], match=headers["ETag"])
    _, headers = c.call("POST", prefix + "/reset")
    c.post(prefix + "/reset", match=headers["ETag"])
    key = prefix + "/credentials"
    c.headers["Submission-Id"] = uuid.uuid4().hex
    h = c.post(key, dict(secret=uuid.uuid4().hex))
    c.headers["Submission-Id"] = uuid.uuid4().hex
    h, _ = c.call("PUT", key + "/" + h["handle"], dict(secret=uuid.uuid4().hex))
    c.call("DELETE", key + "/" + h["handle"])
    del c.headers["Submission-Id"]
    c.post(prefix + "/connect", dict(confirm=True))
    test = c.post(prefix + "/tests/preview")
    reply = c.post(prefix + "/tests", dict(confirmation=test["confirmation"]))
    req = dict(operation="search", term="synthetic", page=1, size=10)
    preview = c.post(provider + "/previews", req)
    time.sleep(1.35)
    results = c.post(provider + "/searches", dict(req, confirmation=preview["confirmation"]))
    altered_provider_replies(reply, preview, results)
    search = results["searchId"]
    record = results["results"][0]["recordId"]
    req = dict(operation="lookup", recordId=record, searchId=search)
    preview = c.post(provider + "/previews", req)
    time.sleep(1.35)
    c.headers.update({"X-Confirmation": preview["confirmation"], "X-Search-ID": search})
    item = c.get(provider + "/records/" + record)["record"]
    del c.headers["X-Confirmation"], c.headers["X-Search-ID"]
    d = c.dataset(
        "Simulated study", dict(rights, source="Zenodo", fetch=True, version=item["versionDoi"])
    )
    req = dict(
        req,
        operation="file",
        dataset=d,
        versionDoi=item["versionDoi"],
        metadataDigest=item["metadataDigest"],
        file=item["files"][0],
    )
    preview = c.post(provider + "/previews", req)
    time.sleep(1.35)
    c.post("/datasets/" + d + "/fetches", dict(req, confirmation=preview["confirmation"]))
    c.post(prefix + "/disconnect")


def main():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-interface-") as root:
        with service(Path(root) / "lab", extra=("--simulate-providers",)) as (host, code, _):
            Checked(host).get("/openapi.json", expected=401)
            c = Checked(host, code)
            operations(c)
            simulated(c)
            c.call("DELETE", "/session")
    missing = {op["operationId"] for _, _, op in routes} - seen
    assert not missing, missing
    print(len(seen), "successful REST operations matched their pinned schemas")


if __name__ == "__main__":
    main()
