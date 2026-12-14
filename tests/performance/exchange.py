"""Write synthetic transfers on one architecture and verify on a second."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
from pathlib import Path

import workloads
from client import lab, sha
from exchange_details import compare, reference
from exchange_review import check_executions
from portability import configuration
from transform import clean

cases = ("A", "B", "C")
labels = (
    "manifest.json",
    "source-01.csv",
    "recipe.json",
    "result.json",
    "environment.json",
    "diagnostics.jsonl",
)


def generate(dest):
    dest.mkdir(mode=0o700)
    with lab() as client:
        for name in cases:
            raw, schema, recipe = workloads.study(name)
            v = client.upload(client.dataset("Synthetic " + name), raw, schema)
            if name == "B":
                v = client.transform(v, clean)
            result = client.fit(v, recipe)
            parts, sums = client.export(result)
            reference(name, parts)
            path = dest / name
            path.mkdir()
            for label, data in parts.items():
                assert label in labels
                (path / label).write_bytes(data)
            (path / "checksums.sha256").write_text(sums)
            print(name, result["environment"]["build"], sha(parts["manifest.json"]))


def inspect(client, folder):
    results = {}
    for name in cases:
        raw, schema, recipe = workloads.study(name)
        path = folder / name
        parts = {label: (path / label).read_bytes() for label in labels if (path / label).is_file()}
        assert parts["source-01.csv"] == raw
        manifest = json.loads(parts["manifest.json"])
        contents = ["manifest.json", *(part["label"] for part in manifest["parts"])]
        assert sorted(contents) == sorted(parts)
        sums = (path / "checksums.sha256").read_text()
        assert sums == "".join(f"{sha(parts[label])}  {label}\n" for label in contents)
        body = dict(
            manifest=manifest,
            checksums=sums,
            reference=json.loads(parts["result.json"]),
            environment=json.loads(parts["environment.json"]),
            plan=json.loads(parts["recipe.json"]),
        )
        assert body["plan"]["recipe"] == recipe
        client.post("/replays/inspect", body)
        d = client.dataset("Verification " + name)
        v = client.upload(d, raw, schema)
        if name == "B":
            v = client.transform(v, clean)
        body["version"] = v["id"]
        if "diagnostics.jsonl" in parts:
            body["diagnosticDraft"] = client.post(
                "/datasets/" + d + "/drafts", parts["diagnostics.jsonl"]
            )["id"]
        _, h = client.call("POST", "/replays/preview", body)
        result = client.wait(client.post("/replays", body, match=h["ETag"]))
        report = result["verification"]
        assert report["cache"] is False
        assert body["environment"]["build"] == result["environment"]["build"]
        destination, _ = client.export(result)
        audit = compare(name, parts, destination, report)
        executions = []
        for files in [parts, destination]:
            raw_env = files["environment.json"]
            expected = json.loads(files["result.json"])["environment"]
            assert sha(raw_env) == expected
            executions.append(dict(configuration(json.loads(raw_env)), sha256=expected))
        check_executions(name, executions, report)
        results[name] = dict(
            executions=executions,
            independent=audit,
            source=body["environment"]["build"],
            destination=result["environment"]["build"],
            manifest=sha(parts["manifest.json"]),
            before=body["reference"]["hashes"]["core"],
            after=result["result"]["hashes"]["core"],
            report=report,
        )
    return results


def guest(root):
    import hosted as h

    folder = root.resolve()
    assert folder.name.startswith("lite-compute-dev-exchange-")
    try:
        volume = h.volume("exchange")
        h.start(volume, True)
        mounts = [
            "type=bind,src=" + str(h.root / p) + ",dst=/trial/" + p + ",readonly"
            for p in ["tests", "testdata", "web/examples", "web/openapi.json"]
        ]
        mounts.append("type=bind,src=" + str(folder) + ",dst=/exchange,readonly")
        result = h.once(
            "verify",
            "-B",
            "/trial/tests/performance/exchange.py",
            "verify",
            data=h.owner,
            network="container:" + h.service,
            mounts=mounts,
            python=True,
        )
        h.stop()
        h.emit(json.loads(result))
        return json.loads(result)
    finally:
        h.cleanup()


def main():
    if sys.argv[1] == "verify":
        import host_client

        print(json.dumps(inspect(host_client.access(sys.stdin.read()), Path("/exchange"))))
        return
    _, target, mode, dest = sys.argv
    folder = Path(dest)
    if target.startswith("lite-compute-dev:"):
        assert mode == "read"
        reports = guest(folder)
    elif mode == "write":
        generate(folder)
        return
    else:
        assert mode == "read"
        with lab() as c:
            reports = inspect(c, folder)
        print(json.dumps(reports))
    for name in cases:
        allowed = ["exact match"] if name == "A" else ["exact match", "within tolerance"]
        assert reports[name]["report"]["state"] in allowed, name


if __name__ == "__main__":
    main()
