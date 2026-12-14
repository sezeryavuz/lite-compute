"""Offline regression for the embedded workflow steps. No GitHub calls."""

# SPDX-License-Identifier: Apache-2.0
import ast
import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import yaml

repo = "sezeryavuz/lite-compute"
location = Path(".github/workflows")


def workflow(name):
    return yaml.load((location / (name + ".yml")).read_text(), Loader=yaml.BaseLoader)


def embedded(step):
    text = step["run"]
    assert text.startswith("python3 -I -S - <<'PY'\n")
    return text.split("\n", 1)[1].removesuffix("PY\n")


def labels():
    doc = workflow("issues")
    assert doc["on"] == {"issues": {"types": ["opened", "edited"]}}
    assert doc["permissions"] == {}
    job = doc["jobs"]["label"]
    assert job["permissions"] == {"issues": "write"}
    assert len(job["steps"]) == 1 and "uses" not in job["steps"][0]
    body = embedded(job["steps"][0])
    assert "$" + "{{" not in body
    tree = ast.parse(body)
    # Exercise just the pure classifier. The HTTP client is never imported here.
    (definition,) = [
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "classify"
    ]
    scope = {}
    exec(compile(ast.Module(body=[definition], type_ignores=[]), "classifier", "exec"), scope)
    f = scope["classify"]
    event = dict(
        repository={"full_name": repo},
        action="opened",
        issue={"number": 42, "title": "[science] $(false)"},
    )
    assert f(event) == (42, "bug")
    # The add-label endpoint has set semantics for retried events.
    added = {f(copy.deepcopy(event)) for _ in range(20)}
    assert added == {(42, "bug")}
    assert f(dict(event, issue=dict(event["issue"], labels=[{"name": "bug"}]))) is None
    for prefix, label in (
        ("docs", "documentation"),
        ("accessibility", "accessibility"),
        ("bug", "bug"),
        ("request", "enhancement"),
        ("approved", None),
        ("release", None),
    ):
        event.update(
            action="edited",
            issue={"number": 42, "title": f"[{prefix}] \x60exit 1\x60\n::stop-commands::"},
        )
        assert f(event) == ((42, label) if label else None)
    event["issue"]["title"] = "[bug] x"
    for invalid in [
        dict(event, action="closed"),
        dict(event, pull_request={"head": {"repo": {"fork": True}}}),
        dict(event, repository={"full_name": "other/repo"}),
        dict(event, issue=dict(event["issue"], number="../tokens")),
    ]:
        assert f(invalid) is None


def require(doc):
    assert set(doc["on"]) == {"push", "pull_request", "workflow_call"}
    assert doc["permissions"] == {"contents": "read"}
    assert "paths" not in doc["on"]["pull_request"] and "paths-ignore" not in doc["on"]["pull_request"]
    assert {"opened", "edited", "synchronize", "reopened"} <= set(doc["on"]["pull_request"]["types"])
    assert set(doc["jobs"]) == {
        "quality",
        "studies",
        "browser",
        "numerics",
        "distributions",
        "container",
        "required",
    }
    for name, job in doc["jobs"].items():
        assert job["runs-on"] == "ubuntu-24.04" and int(job["timeout-minutes"]) <= 30
        assert job.get("permissions", {}) == {}
        assert "continue-on-error" not in job
        if name != "required":
            assert "if" not in job
            checkout = job["steps"][0]
            assert re.fullmatch("actions/checkout@[0-9a-f]{40}", checkout["uses"])
            assert checkout["with"] == {"persist-credentials": "false"}
        for step in job["steps"]:
            assert "continue-on-error" not in step and "if" not in step
            assert "secrets." not in str(step) and "github.event." not in str(step)
            assert "uses" not in step or step is job["steps"][0]
    for name, part in {
        "numerics": "estimators",
        "studies": "rest",
        "browser": "browser",
        "distributions": "distributions",
    }.items():
        last = doc["jobs"][name]["steps"][-1]
        assert last["run"] == "sh tests/maintenance/studies.sh " + part
    checks = [job["name"] for job in doc["jobs"].values()]
    assert len(set(checks)) == len(checks)
    assert doc["jobs"]["required"]["name"] == "LiteCompute required"
    image_steps = doc["jobs"]["container"]["steps"]
    assert image_steps[1]["run"] == "sh tests/maintenance/container.sh"
    assert image_steps[2]["run"].splitlines() == [
        "python3 -B packaging/install.py",
        "sh tests/maintenance/rebuild_image.sh",
    ]
    required = doc["jobs"]["required"]
    assert required["if"] == "always()" and set(required["needs"]) == set(doc["jobs"]) - {"required"}
    return required


def gates():
    doc = workflow("checks")
    required = require(doc)
    body = embedded(required["steps"][0])

    def accepted(needs):
        return (
            subprocess.run(
                [sys.executable, "-I", "-S", "-"],
                input=body,
                text=True,
                capture_output=True,
                env={"OUTCOMES": json.dumps(needs)},
                timeout=3,
            ).returncode
            == 0
        )

    success = {name: {"result": "success"} for name in required["needs"]}
    assert accepted(success)
    assert not accepted({**success, "unexpected": {"result": "success"}})
    for name in success:
        assert not accepted({k: v for k, v in success.items() if k != name})
        for outcome in ("skipped", "cancelled", "failure", "unexpected", None):
            assert not accepted({**success, name: {"result": outcome}})
    # Deliberately damage a disposable copy. The source fixture must remain intact.
    for name in (
        "persist",
        "filter",
        "permission",
        "skip",
        "duplicate",
        "distribution",
        "browser",
        "browser-name",
        "browser-needs",
        "rebuild",
        "needs",
    ):
        bad = copy.deepcopy(doc)
        if name == "persist":
            bad["jobs"]["quality"]["steps"][0]["with"]["persist-credentials"] = "true"
        if name == "filter":
            bad["on"]["pull_request"]["paths-ignore"] = [".github/**", "go.sum", "packaging/**"]
        if name == "permission":
            bad["permissions"]["contents"] = "write"
        if name == "duplicate":
            bad["jobs"]["numerics"]["steps"][-1] = bad["jobs"]["studies"]["steps"][-1]
        if name == "browser":
            bad["jobs"]["browser"]["steps"][-1] = bad["jobs"]["studies"]["steps"][-1]
        if name == "browser-name":
            bad["jobs"]["browser"]["name"] = bad["jobs"]["studies"]["name"]
        if name == "browser-needs":
            bad["jobs"]["required"]["needs"].remove("browser")
        if name == "rebuild":
            bad["jobs"]["container"]["steps"][2]["run"] = "true"
        if name == "distribution":
            bad["jobs"]["distributions"]["steps"][-1] = bad["jobs"]["numerics"]["steps"][-1]
        if name == "needs":
            bad["jobs"]["required"]["needs"].remove("distributions")
        if name == "skip":
            bad["jobs"]["container"]["if"] = "false"
        try:
            require(bad)
        except AssertionError:
            continue
        raise AssertionError("Unsafe workflow accepted")
    assert require(workflow("checks")) == required
    candidate = workflow("candidate")
    assert candidate["on"] == {"push": {"tags": ["v*"]}} and candidate["permissions"] == {
        "contents": "read"
    }
    assert candidate["jobs"]["verify"] == {"needs": "signed", "uses": "./.github/workflows/checks.yml"}
    assert "environment" not in candidate["jobs"]["signed"]
    ast.parse(embedded(candidate["jobs"]["signed"]["steps"][0]))


if __name__ == "__main__":
    labels()
    gates()
    print("Issue edits, forks, dependency and workflow changes and required-job controls passed")
