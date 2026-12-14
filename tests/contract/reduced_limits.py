"""Keep saved studies readable when lowering the limits for fresh work."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
from pathlib import Path

from client import Client, service, sha
from motion import check, raw, recipe, schema
from recovery import command
from validation import submit, wait_for


def apply(root, patch, name):
    library = root / "library"
    proposal = root / "proposal.json"
    proposal.write_text(json.dumps(patch))
    snapshot = root / name
    anchor = command("backup", "--data", library, "--out", snapshot)
    command("verify-backup", "--from", snapshot, "--sha256", anchor)
    cmd = ["policy", "--data", library, "--file", proposal]
    catalog = library / "catalog.sqlite"
    before = sha(catalog.read_bytes())
    review = json.loads(command(*cmd))
    assert not review["applied"] and not review["savedRemoval"]
    assert before == sha(catalog.read_bytes())
    updated = json.loads(command(*cmd, "--confirm", review["revision"], "--backup-sha256", anchor))
    assert updated["applied"] and updated["proposed"] == dict(updated["previous"], **patch)
    return updated


def main(root):
    library = root / "library"
    with service(library, profile="laptop") as (host, code, _):
        c = Client(host, code)
        study = c.dataset("Motion")
        addition = "/datasets/" + study + "/drafts"
        v = c.upload(study, raw, schema)
        r = c.fit(v, recipe)
        package = c.export(r)
        review = c.post(addition, raw)
        pending, h = c.call("PUT", "/drafts/" + review["id"] + "/schema", schema)
        match = h["ETag"]
        assert pending["table"]["rows"] == 7
    example = dict(saved=8589934592, source=268435456, rows=1000000, columns=128, queue=6)
    reduced = apply(root, example, "initial")
    with service(library, fresh=False) as (host, code, _):
        c = Client(host, code)
        assert c.get("/storage")["limits"] == reduced["proposed"]
        check(v, c.replay(v, package), 0)

    patch = dict(rows=6, columns=2, queue=0, buffer=127)
    update = apply(root, patch, "earlier")
    assert update["oversizedVersions"] == 1 and update["oversizedReviews"] == 1
    with service(library, fresh=False) as (host, code, _):
        c = Client(host, code)
        assert c.get("/storage")["limits"] == update["proposed"]
        assert c.get("/runs/" + r["id"]) == r
        assert c.export(r) == package
        assert c.get("/runs/" + r["id"] + "/membership?kind=missing")["items"] == [6]
        path = "/versions/" + v["id"]
        assert len(c.get(path + "/records")["items"]) == 7
        assert not c.get("/methods/" + recipe["method"] + "?version=" + v["id"])["available"]
        assert c.post(path + "/preview", recipe, expected=422)["error"]["code"] == "ROWS"
        assert c.post("/runs/" + r["id"] + "/replays/preview", expected=422)["error"]["code"] == "ROWS"
        refusal = c.post(
            "/datasets/" + study + "/versions", dict(draft=review["id"]), match=match, expected=422
        )
        assert refusal["error"]["code"] == "ROWS"
        assert c.get("/drafts/" + review["id"])["table"]["rows"] == 7
        c.upload(study, raw, schema, bad="ROWS")
        exact_six = b"\n".join(raw.splitlines()[:7]) + b"\n"
        draft = c.post(addition, exact_six)
        validated, _ = submit(c, draft, schema)
        ready, h = wait_for(c, validated, "succeeded")
        current = c.post("/datasets/" + study + "/versions", dict(draft=ready["id"]), match=h["ETag"])
        assert current["table"]["rows"] == 6
        result = c.fit(current, recipe)
        assert result["result"]["counts"] == dict(total=6, selected=6, used=5)
        assert c.get("/storage")["queue"]["queued"] == 0
        ordinary = dict(
            format="csv",
            columns=[
                dict(id="t", name="time", type="int64", unit="s"),
                dict(id="d", name="distance", type="int64", unit="m"),
            ],
        )
        c.upload(study, raw, ordinary, bad="INTEGER")
        ordinary["columns"][1]["nulls"] = [""]
        c.upload(study, raw, ordinary, bad="ROWS")
        inputs = c.upload(study, exact_six, ordinary)
        assert inputs["table"]["quality"]["bufferMiB"] == 127
        assert c.get("/runs/" + r["id"]) == r
        approved = c.post(addition, exact_six)
        _, h = c.call("PUT", "/drafts/" + approved["id"] + "/schema", ordinary)
        earlier = h["ETag"]

    fewer = apply(root, dict(columns=1), "narrow")
    assert fewer["oversizedVersions"] == 3
    with service(library, fresh=False) as (host, code, _):
        c = Client(host, code)
        failure, _ = c.call("PUT", "/drafts/" + approved["id"] + "/schema", ordinary, expected=422)
        assert failure["error"]["code"] == "WIDTH" and "allows 1." in failure["error"]["message"]
        old = "/versions/" + current["id"]
        assert c.post(old + "/preview", recipe, expected=422)["error"]["code"] == "WIDTH"
        assert len(c.get(old + "/records")["items"]) == 6
        assert len(c.get("/versions/" + inputs["id"] + "/records")["items"]) == 6
        refusal = c.post(
            "/datasets/" + study + "/versions", dict(draft=approved["id"]), match=earlier, expected=422
        )
        assert refusal["error"]["code"] == "WIDTH"

    smaller = apply(root, dict(columns=2, source=len(exact_six) - 1), "source")
    assert smaller["oversizedVersions"] == 3
    with service(library, fresh=False) as (host, code, _):
        c = Client(host, code)
        assert c.post(old + "/preview", recipe, expected=413)["error"]["code"] == "SOURCE_SIZE"
        draft_path = "/drafts/" + approved["id"]
        c.post(draft_path + "/inspect", dict(format="csv"), expected=413)
        c.call("PUT", draft_path + "/schema", ordinary, expected=413)
        assert c.export(r) == package
        assert len(c.get(old + "/records")["items"]) == 6

    apply(root, dict(columns=128, source=268435456, rows=1000000), "restored")
    with service(library, fresh=False) as (host, code, _):
        c = Client(host, code)
        assert c.get("/methods/" + recipe["method"] + "?version=" + v["id"])["available"]
        check(v, c.replay(v, package), 0)
        assert c.export(r) == package
    print(
        "documented operator policy, retained origin, exact limits, no wait queue and 127 MiB buffer passed"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-policy-") as tmp:
        main(Path(tmp))
