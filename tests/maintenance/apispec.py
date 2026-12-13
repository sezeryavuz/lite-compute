# SPDX-License-Identifier: Apache-2.0
"""Acquire the pinned OpenAPI schema separately, then validate entirely offline."""

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import jsonschema_rs

path = Path("build/standards/openapi-2026-11-05.json")
sha = "4751a7777357b26b09a9a61b9addd08081de2e65cf80d3ae0df2b4cd931b2d7b"
url = "https://spec.openapis.org/oas/3.1/schema/2026-11-05"


def verify():
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise SystemExit("OpenAPI reference digest mismatch")


def acquire():
    if not path.exists():
        body = subprocess.check_output(
            ["curl", "-q", "--proto", "=https", "-fsS", "--max-time", "60", "--retry", "3", url]
        )
        if hashlib.sha256(body).hexdigest() != sha:
            raise SystemExit("Unexpected OpenAPI reference")
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open("xb") as dest:
            dest.write(body)
    verify()


def routes():
    files = Path("internal/api").glob("*.go")
    source = "\n".join(f.read_text() for f in files if not f.name.endswith("_test.go"))
    actual = {("post", "/session"): ""}
    prefix = re.search(r'const prefix = "(/settings/providers/zenodo)"', source)[1]
    for verb, route, grant in re.findall(r's\.route\("(\w+) ([^"]+)", "([^"]*)"', source):
        actual[verb.lower(), route] = grant
    for verb, suffix, grant in re.findall(r's\.route\("(\w+) "\+prefix\+"([^"]+)", "([^"]*)"', source):
        actual[verb.lower(), prefix + suffix] = grant
    loop = re.search(r"for _, suffix := range \[\]string{([^}]+)}", source)[1]
    for suffix in re.findall('"([^"]+)"', loop):
        actual["post", prefix + suffix] = "owner"
    return actual


def validate():
    verify()
    doc = json.loads(Path("web/openapi.json").read_text())
    assert doc["openapi"] == "3.1.1" and doc["servers"] == [{"url": "/api/v1"}]
    validator = jsonschema_rs.Draft202012Validator(json.loads(path.read_bytes()), offline=True)
    validator.validate(doc)
    assert not validator.is_valid(dict(doc, openapi="2.0"))
    schema = doc["components"]["schemas"]
    assert all(
        item.startswith("#/components/") for item in re.findall(r'"\$ref": "([^"]+)"', json.dumps(doc))
    )
    for rule in schema.values():
        local = {"components": doc["components"], **rule}
        checker = jsonschema_rs.Draft202012Validator(local, offline=True)
        for example in rule.get("examples", []):
            checker.validate(example)
    paths = doc["paths"]
    names = set()
    missing = routes()
    for route, methods in paths.items():
        for verb, operation in methods.items():
            name = operation["operationId"]
            assert name not in names
            names.add(name)
            grant = missing.pop((verb, route))
            assert not grant or grant in operation["x-required-grants"], name
            if grant == "owner":
                assert operation["security"] == [{"session": []}]
            if verb != "get" and name != "pair":
                assert {"$ref": "#/components/parameters/Intent"} in operation["parameters"]
    assert not missing, missing
    print(len(names), "operations and", len(schema), "local schemas checked")


if __name__ == "__main__":
    if sys.argv[1:] == ["--acquire"]:
        acquire()
    elif sys.argv[1:]:
        raise SystemExit("Unexpected argument")
    else:
        validate()
