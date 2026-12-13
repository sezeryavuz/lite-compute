"""Check owner diagnostics without persisting or disclosing any work inputs."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import time
import uuid
from pathlib import Path

from client import Client, service, sha
from interface import Checked
from motion import raw, recipe, schema
from validation import submit, wait_for


def snapshot(c, workers):
    for _ in range(100):
        data = c.get("/storage")
        if data["queue"]["active"] == 0 and data["activity"]["workers"] == workers:
            return data
        time.sleep(0.02)
    raise AssertionError("missing terminal timing")


def exercise(root):
    db = root / "library"
    canary = "SYNTHETIC_" + uuid.uuid4().hex
    with service(db) as (host, code, _):
        owner = Checked(host, code)
        empty = snapshot(owner, 0)
        assert empty["activity"]["retained"] == 0
        assert empty["alerts"] == ["BACKUP_OVERDUE"]
        assert empty["restoreAgeSeconds"] is None
        client = Client(host)
        client.get("/storage", expected=401)
        d = owner.dataset(canary)
        delegation = owner.post(
            "/clients", dict(grants=["data:read"], datasets=[d], expires=int(time.time()) + 120)
        )
        Client(host, bearer=delegation["token"]).get("/storage", expected=403)
        replica = owner.post("/datasets/" + d + "/drafts", raw)
        invalid = dict(schema, columns=schema["columns"][:1])
        for n in (1, 2):
            attempt, _ = submit(owner, replica, invalid)
            draft, _ = wait_for(owner, attempt, "failed")
            assert "records" not in draft["validation"]["error"]
            state = snapshot(owner, n)
            assert state["activity"]["failed"] == n
            assert ("REPEATED_FAILURE" in state["alerts"]) == (n == 2)
        version = owner.upload(d, raw, schema)
        owner.fit(version, recipe)
        route = "/versions/" + version["id"] + "/preview"
        key = uuid.uuid4().hex
        for _ in range(4):
            owner.post(route, dict(recipe, method=canary), expected=422, key=key)
        state = snapshot(owner, 3)
        activity = state["activity"]
        assert activity["rejected"] == activity["codes"]["METHOD"] == 4
        assert activity["codes"]["CSV"] == 2
        assert activity["cancelled"] == 0 and activity["failed"] == 2
        assert activity["requests"] + activity["workers"] == activity["retained"]
        assert len(activity["recent"]) == sum(activity["codes"].values()) == 6
        timings = {row["activity"]: row for row in activity["timings"]}
        assert timings["validation worker"]["count"] == 2
        assert timings["analysis worker"]["count"] == 1
        assert timings["analyse"]["count"] == 6
        assert all(0 <= row["maxMs"] <= row["totalMs"] for row in timings.values())
        encoded = json.dumps(state)
        assert all(v not in encoded for v in (canary, key, d, code, replica["id"], delegation["token"]))
        catalog = db / "catalog.sqlite"
        before = sha(catalog.read_bytes())
        owner.post("/storage/cleanup/preview", {})
        assert owner.get("/storage")["activity"] == activity
        assert before == sha(catalog.read_bytes())
        assert not any((db / "diagnostics").iterdir())
    with service(db, fresh=False) as (host, code, _):
        state = snapshot(Checked(host, code), 0)
        assert state["activity"] == empty["activity"]
        assert state["usage"]["versions"] == 1
    print("owner-only activity, redaction, retry counts, repeated failures, expiry on restart passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-activity-") as temp:
        exercise(Path(temp))
