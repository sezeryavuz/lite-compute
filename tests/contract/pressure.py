# SPDX-License-Identifier: Apache-2.0
"""Drive the installed binary through saved-data pressure and a deliberate removal."""

import json
import tempfile
import uuid
from pathlib import Path

from client import Client, service
from formats import col
from motion import check, raw, recipe, schema
from recovery import command


def configure(root, ratio):
    lib = root / "library"
    rollback = root / ("snapshot-" + str(ratio))
    anchor = command("backup", "--data", lib, "--out", rollback)
    command("verify-backup", "--from", rollback, "--sha256", anchor)
    settings = root / "policy.json"
    args = ["policy", "--data", lib, "--file", settings]
    settings.write_text("{}")
    used = json.loads(command(*args))["usage"]["saved"]
    settings.write_text(json.dumps(dict(saved=used * 10000 // ratio)))
    review = json.loads(command(*args))
    assert not review["applied"] and not review["savedRemoval"]
    result = json.loads(command(*args, "--confirm", review["revision"], "--backup-sha256", anchor))
    assert result["applied"] and result["previous"] == review["previous"]


def exercise(root):
    lib = root / "library"
    with service(lib) as (host, code, _):
        c = Client(host, code)
        version = c.upload(c.dataset("Keep"), raw, schema)
        run = c.fit(version, recipe)
        package = c.export(run)
        spare = c.dataset("Remove only after export")
        blob = b"body\n" + (b"x" * 16384 + b"\n") * 1536
        v = c.upload(spare, blob, dict(format="csv", columns=[col("body", "text")]))
        identity = v["raw"]
    for ratio, warning in ((8050, "STORAGE_HIGH"), (9550, "CLEAN_DISPOSABLE"), (9955, "CAPACITY")):
        configure(root, ratio)
        with service(lib, False) as (host, code, _):
            c = Client(host, code)

            def usage():
                return c.get("/storage")["usage"]

            observed = usage()
            assert observed["warning"] == warning, observed
            assert c.get("/versions/" + v["id"])["raw"] == identity
            assert c.get("/runs/" + run["id"]) == run
            if ratio == 8050:
                assert observed["available"] > 0
            if ratio == 9550:
                disposable = lib / "cache" / "lc-ephemeral"
                disposable.write_bytes(b"test")
                saved = usage()["saved"]
                c.dataset("New metadata")
                assert not disposable.exists()
                assert usage()["saved"] >= saved
            if ratio != 9955:
                continue
            # Rejected writes never reach staging or allocate a new retry record.
            assert observed["available"] == 0 and observed["savedControl"] > 0
            for _ in range(25):
                denied = c.post("/datasets/" + spare + "/drafts", raw, expected=429)
                assert denied["error"]["code"] == "SAVED_LIMIT"
            assert usage()["catalogue"] == observed["catalogue"]
            counts = c.get("/storage")["activity"]
            assert counts["rejected"] == counts["codes"]["SAVED_LIMIT"] == 25
            assert usage()["staging"] == usage()["reserved"] == 0
            assert package == c.export(run)
            key = uuid.uuid4().hex
            claim = dict(mode="receipt", audience="lab")
            path = "/runs/" + run["id"] + "/exports"
            _, h = c.call("POST", path + "/preview", claim)
            ex = c.post(path, claim, key=key, match=h["ETag"])
            assert c.post(path, claim, key=key, match=h["ETag"]) == ex
            assert b"checksums.sha256" in c.get("/exports/" + ex["id"] + "/bundle", raw=True)
            assert usage()["staging"] == usage()["scratch"] == 0
            preview, h = c.call("GET", "/datasets/" + spare + "/deletion-preview")
            removal = dict(
                confirmation="delete dataset and dependent records", revision=preview["revision"]
            )
            c.call("DELETE", "/datasets/" + spare, removal, match=h["ETag"])
            c.get("/versions/" + v["id"], expected=404)
            assert usage()["available"] > len(blob) // 2
            check(version, c.replay(version, package), 0)
    print("80 and 95 percent pressure, protected export, 25 refusals, removal and replay passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-pressure-") as d:
        exercise(Path(d))
