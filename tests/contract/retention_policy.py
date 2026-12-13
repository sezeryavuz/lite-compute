"""Repeated retention changes must preserve earlier, tighter deadlines."""

# SPDX-License-Identifier: Apache-2.0
import json
import sqlite3
import tempfile
from pathlib import Path

from client import Client, service
from motion import check, raw, recipe, schema
from recovery import command
from reduced_limits import apply


def deadlines(library, created=False):
    db = sqlite3.connect((library / "catalog.sqlite").as_uri() + "?mode=ro", uri=True)
    try:
        if created:
            return dict(db.execute("SELECT id,created FROM records WHERE kind IN ('draft','export')"))
        return dict(db.execute("SELECT id,expires FROM records WHERE kind IN ('draft','export')"))
    finally:
        db.close()


def cycles(root):
    library = root / "library"
    with service(library) as (host, code, _):
        c = Client(host, code)
        dataset = c.dataset("Retention windows")
        v = c.upload(dataset, raw, schema)
        result = c.fit(v, recipe)
    apply(root, dict(draftHours=2), "first")
    draft = "/datasets/" + dataset + "/drafts"
    with service(library, False) as (host, code, _):
        c = Client(host, code)
        pending = c.post(draft, raw)
        reviewed = c.post(draft, raw)
        approved, _ = c.call("PUT", "/drafts/" + reviewed["id"] + "/schema", schema)
        package = c.export(result)
    early = deadlines(library)
    assert len(early) == 3
    apply(root, dict(draftHours=6), "raised")
    assert deadlines(library) == early
    with service(library, False) as (host, code, _):
        c = Client(host, code)
        recent = c.post(draft, raw)
    started = deadlines(library, created=True)[recent["id"]]
    new = apply(root, dict(draftHours=4), "lowered")
    assert new["eligibleArtifacts"] == 0, new["eligibleArtifacts"]
    assert new["shortened"] == 1 and approved["reviewed"] > 0
    assert deadlines(library) == {**early, recent["id"]: started + 4 * 3600}
    with service(library, False) as (host, code, _):
        c = Client(host, code)
        assert c.get("/drafts/" + pending["id"]) == pending
        assert c.get("/drafts/" + reviewed["id"]) == approved
        assert c.get("/drafts/" + recent["id"]) == recent
        check(v, c.replay(v, package), 0)
    proposal = root / "preview.json"
    proposal.write_text('{"draftHours":1}')
    rollback = command("backup", "--data", library, "--out", root / "rollback")
    args = ["policy", "--data", library, "--file", proposal]
    review = json.loads(command(*args))
    assert review["eligibleArtifacts"] == 0

    def age_draft(seconds):
        # Move creation and expiry together on this stopped, disposable
        # database. The object's identity, contents and size stay fixed.
        db = sqlite3.connect(library / "catalog.sqlite")
        try:
            with db:
                assert (
                    db.execute(
                        "UPDATE records SET created=created-?,expires=expires-? WHERE id=?",
                        (seconds, seconds, pending["id"]),
                    ).rowcount
                    == 1
                )
        finally:
            db.close()

    age_draft(600)
    changed = json.loads(command(*args))
    assert changed["eligibleArtifacts"] == 0 and changed["revision"] != review["revision"]
    command(*args, "--confirm", review["revision"], "--backup-sha256", rollback, ok=False)
    age_draft(3100)
    earliest = apply(root, dict(draftHours=1), "hourly")
    assert earliest["eligibleArtifacts"] == 1
    assert earliest["reclaimable"]["draft"]["count"] == 1
    assert earliest["reclaimable"]["unreferenced"] == dict(count=1, bytes=len(raw))
    with service(library, False) as (host, code, _):
        c = Client(host, code)
        c.get("/drafts/" + pending["id"], expected=404)
        assert c.get("/drafts/" + reviewed["id"]) == approved
        assert c.get("/drafts/" + recent["id"]) == recent
        assert c.get("/runs/" + result["id"]) == result
        check(v, c.replay(v, package), 0)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-windows-") as tmp:
        cycles(Path(tmp))
    print("Changing deadlines, stale confirmation, dry cleanup and replay after expiry passed")
