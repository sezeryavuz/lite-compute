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


def recipe_contract(schema):
    # Public schemas and the data-stage validator must accept the same field sets.
    sys.path.insert(0, str(Path("workers").resolve()))
    from options import BASE, FLAGS, NOTES, PARAMS, current_version

    assert {key[7:] for key in schema if key.startswith("Recipe_")} == set(PARAMS) | {"ols1", "summary"}
    assert set(schema["Design"]["properties"]) == FLAGS | NOTES | {
        "kind",
        "studyType",
        "allocation",
        "independent",
        "unitKey",
        "visit",
        "bivariateNormal",
    }
    for key, extra in PARAMS.items():
        properties = schema["Recipe_" + key]["properties"]
        assert properties["method"]["const"] == key + "@" + current_version(key)
        assert set(properties) == BASE | extra, (key, set(properties) ^ (BASE | extra))

    recipe = jsonschema_rs.Draft202012Validator(
        {"components": {"schemas": schema}, **schema["Recipe"]}, offline=True
    )
    stored = jsonschema_rs.Draft202012Validator(
        {"components": {"schemas": schema}, **schema["StoredRecipe"]}, offline=True
    )
    retired = sorted(
        f"{key}@1.0.{n}" for key in PARAMS for n in range(int(current_version(key).split(".")[-1]))
    )
    assert schema["StoredRecipe"]["oneOf"][1]["properties"]["method"]["enum"] == retired
    for name in retired:
        archived = dict(method=name, originalFields=True)
        assert not recipe.is_valid(archived) and stored.is_valid(archived)
    for invalid in ("profile@1.0.2", "unlisted@1.0.0", "profile", None):
        assert not stored.is_valid(dict(method=invalid, columns=["id"]))
    for scope in ("Run", "BundlePlan", "Preview", "ReplayPreview"):
        expected = "StoredRecipe" if scope in ("Run", "BundlePlan") else "Recipe"
        assert schema[scope]["properties"]["recipe"]["$ref"] == "#/components/schemas/" + expected
    welch = schema["Recipe"]["examples"][1]
    stored.validate(welch)
    archived = dict(welch, method="welch@1.0.0")
    assert stored.is_valid(archived) and not recipe.is_valid(archived)
    for bad in (
        dict(symmetry=True),
        dict(commonVariance=True),
        dict(alternative="less"),
        dict(exploratory=1),
    ):
        assert not recipe.is_valid({**welch, **bad})
    for bad in (
        dict(dependent=True),
        dict(assignment=False),
        dict(visit="time"),
        dict(studyType="sample"),
        dict(allocation=" "),
    ):
        assert not recipe.is_valid(dict(welch, design={**welch["design"], **bad}))
    family = dict(
        method="holm@1.0.0",
        columns=["p"],
        hypotheses=["a", "b"],
        family="declared",
        floatReview=True,
        inputKind="ordinary",
        marginal=dict(lower="lo", upper="hi", level="0.95"),
    )
    recipe.validate(family)
    recipe.validate(dict(family, method="bh@1.0.1", dependence="positive"))
    for bad in (
        dict(inputKind="simultaneous"),
        dict(hypotheses=["a", "a"]),
        dict(marginal=dict(lower="lo", upper="hi")),
        dict(marginal=dict(lower="lo", upper="hi", level=0.9)),
        dict(method="bh@1.0.1"),
        dict(method="bh@1.0.0", dependence="positive"),
    ):
        assert not recipe.is_valid({**family, **bad})
    normal = dict(
        method="distribution@1.0.5",
        response="p",
        parameters=dict(location=0, scale=1),
        distribution="norm",
        operation="quantile",
        floatReview=True,
        quantileUnit="s",
    )
    recipe.validate(normal)
    for bad in (
        dict(parameters=dict(mean=0)),
        dict(operation="cdf"),
        dict(distribution="pois", parameters=dict(mean=1)),
    ):
        assert not recipe.is_valid({**normal, **bad})


def library_names(schema):
    library = schema["BLASTargets"]
    families = library["x-litecompute-targets"]
    assert set(families) == {"amd64", "arm64"}
    source = Path("internal/runner/blas.go").read_text()
    for arch, variable in (("amd64", "x86Names"), ("arm64", "armNames")):
        values = source.split("var " + variable + " = [...]string{", 1)[1].split("}", 1)[0]
        assert families[arch] == sorted(re.findall(r'"(\w+)"', values))
    allowed = families["amd64"] + families["arm64"]
    assert library["items"]["enum"] == sorted(set(allowed)) == sorted(allowed)
    check = jsonschema_rs.Draft202012Validator(library, offline=True)
    for value in (None, [True], ["Haswell"], ["Zen"] * 3, ["unrecognized", "unrecognized"]):
        assert not check.is_valid(value)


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
    recipe_contract(schema)
    library_names(schema)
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
