"""Access to measured rows does not grant access to a file's catalogue record."""

# SPDX-License-Identifier: Apache-2.0
import json
import tempfile
import time
import uuid
from pathlib import Path

from client import rights, service
from interface import Checked
from provider_access import online, preview, profile, transfer, zen
from validation import cancel, submit, version_path, wait_for

spec = dict(
    format="csv",
    columns=[
        dict(id="key", name="key", type="id"),
        dict(id="reading", name="reading", type="int64", unit="1"),
    ],
)


def wait(c, op):
    budget = c.get(profile)
    pause = budget["earliestMs"][op] - budget["nowMs"]
    assert pause <= 3000
    if pause > 0:
        time.sleep(pause / 1000 + 0.04)


def acquire(owner, client, dataset):
    lookup = client.post(preview, dict(operation="lookup", recordId="1"))
    client.headers["X-Confirmation"] = lookup["confirmation"]
    wait(owner, "lookup")
    record = client.get(online + "/records/1")["record"]
    del client.headers["X-Confirmation"]
    proposal = dict(
        operation="file",
        recordId=record["recordId"],
        dataset=dataset,
        file=record["files"][0],
        versionDoi=record["versionDoi"],
        metadataDigest=record["metadataDigest"],
    )
    reviewed = client.post(preview, proposal)
    proposal["confirmation"] = reviewed["confirmation"]
    wait(owner, "file")
    path = "/datasets/" + dataset + "/fetches"
    key = uuid.uuid4().hex
    draft, first = client.call("POST", path, proposal, key=key, expected=202)
    retry, second = client.call("POST", path, proposal, key=key, expected=202)
    assert second["Idempotency-Replayed"] == "true"
    assert first["ETag"] == second["ETag"]
    assert retry == draft
    origin = owner.get("/drafts/" + draft["id"])["origin"]
    assert origin["metadataDigest"] == record["metadataDigest"]
    return draft, origin


def check(host, owner, metadata):
    grant = dict(rights, source="Zenodo", fetch=True, version="10.0000/example.1", metadata=metadata)
    dataset = owner.dataset("Destination", grant)

    def issue(grants, status=201):
        body = dict(grants=grants, datasets=[dataset], expires=int(time.time()) + 180)
        item = owner.post("/clients", body, expected=status)
        if status == 201:
            return Checked(host, bearer=item["token"])

    writer = issue(transfer)
    rows = issue(["data:read", "data:write"])
    reader = issue(["data:read", "catalog:read"], 201 if metadata else 403)
    draft, origin = acquire(owner, writer, dataset)

    def found(c, q="recordId=1"):
        return {item["id"] for item in c.get("/datasets?" + q)["items"]}

    assert dataset not in found(owner)
    assert dataset not in found(owner, "q=example.csv")
    rows.get("/datasets?recordId=1", expected=403)

    def private(data):
        assert "origin" not in data
        content = json.dumps(data)
        for term in ("example.csv", grant["version"], "metadataDigest", origin["metadataDigest"]):
            assert term not in content

    private(draft)
    path = "/drafts/" + draft["id"]
    private(rows.get(path))
    private(rows.get("/datasets/" + dataset + "/drafts"))
    assert rows.get(path) == draft
    if reader:
        assert reader.get(path)["origin"] == origin
    checked, _ = rows.call("PUT", path + "/schema", spec)
    private(checked)
    key = uuid.uuid4().hex
    job, _ = submit(rows, draft, spec, key=key)
    private(job)
    reviewed, headers = wait_for(rows, job, "succeeded")
    private(reviewed)
    again, repeated = submit(rows, draft, spec, key=key)
    assert repeated["Idempotency-Replayed"] == "true"
    assert again == reviewed == cancel(rows, job)
    assert reviewed["table"]["sample"] == [["001", "8"], ["002", "9"]]
    saved, privileged = owner.call("GET", path)
    assert saved.pop("origin") == origin and saved == reviewed
    assert privileged["ETag"] != headers["ETag"]
    values = dict(draft=draft["id"])
    versions = version_path(dataset)
    rows.post(versions, values, match=privileged["ETag"], expected=412)
    key = uuid.uuid4().hex
    frozen = rows.post(versions, values, match=headers["ETag"], key=key)
    private(frozen)
    assert rows.post(versions, values, match=headers["ETag"], key=key) == frozen
    version = "/versions/" + frozen["id"]
    assert rows.get(version) == frozen
    private(rows.get(versions + "?view=summary"))
    for query in ("", "?view=full"):
        assert rows.get(versions + query)["items"] == [frozen]
        assert owner.get(versions + query)["items"][0]["origin"] == origin
    assert owner.get(version)["origin"] == origin
    if reader:
        assert reader.get(version)["origin"] == origin
        assert reader.get(versions + "?view=full")["items"][0]["origin"] == origin
        assert found(reader) == found(reader, "q=EXAMPLE.CSV") == {dataset}
        assert not found(issue(["catalog:read"]))
    assert dataset in found(owner, "recordId=1&format=csv&q=example.csv")
    for query in ("recordId=1&format=tsv", "recordId=2", "recordId=1&q=absent", "q=example.cs"):
        assert dataset not in found(owner, query)
    for value in ("", "0", " 1", "01", "1.0", "-1", "1" * 19, "1&recordId=1", "%XX"):
        owner.get("/datasets?recordId=" + value.replace(" ", "%20"), expected=422)
    copied = owner.upload(dataset, b"key,reading\n001,8\n002,9\n", spec, frozen["id"])
    assert "origin" not in copied
    for view in ("summary", "full"):
        base = versions + "?view=" + view + "&recordId="
        for record in ("1", "2"):
            rows.get(base + record, expected=403)
        for value in ("", "0", "01", "1&recordId=2", "%XX"):
            owner.get(base + value, expected=422)
        for c in (owner, reader) if reader else (owner,):
            first = c.get(base + "1&limit=1")
            assert "nextOffset" not in first and len(first["items"]) == 1
            item = first["items"][0]
            assert item["id"] == frozen["id"]
            if view == "summary":
                assert item["recordId"] == "1" and item["fileKey"] == "example.csv"
                assert "origin" not in item
                assert "recordId" not in c.get(versions + "?view=summary")["items"][0]
            else:
                assert item["origin"] == origin
            assert c.get(base + "1&offset=1") == c.get(base + "2") == {"items": []}
    return version, origin


def main():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-file-origin-") as tmp:
        library = Path(tmp) / "library"
        with service(library, extra=("--simulate-providers",)) as (host, code, _):
            owner = Checked(host, code)
            owner.post(zen + "/connect", dict(confirm=True))
            originals = [check(host, owner, metadata) for metadata in (False, True)]
            copied = owner.dataset(
                "Same citation", dict(rights, source="Zenodo", fetch=True, version="10.0000/example.1")
            )
            owner.upload(copied, b"key,reading\n001,8\n002,9\n", spec)
            assert copied not in {d["id"] for d in owner.get("/datasets?recordId=1")["items"]}
            totals = owner.get(profile)["usage"]
            assert totals["metadata"] == 4 and totals["transfers"] == 2
        with service(library, fresh=False) as (host, code, _):
            owner = Checked(host, code)
            datasets = set()
            for version, origin in originals:
                saved = owner.get(version)
                assert saved["origin"] == origin
                datasets.add(saved["dataset"])
            assert len(datasets) == 2
            for q in ("recordId=1", "q=Example.csv", "recordId=1&format=csv&q=reading"):
                assert {d["id"] for d in owner.get("/datasets?" + q)["items"]} == datasets
            first, second = [
                owner.get("/datasets?recordId=1&limit=1&offset=" + str(n))["items"][0]["id"]
                for n in (0, 1)
            ]
            assert datasets == {first, second}
            assert not owner.get("/datasets?recordId=1&limit=1&offset=2")["items"]
        print("Frozen acquisitions, scoped search, paging and a local copy were distinguished offline")
        print("Row grants, scoped validators, retries and retained transfer evidence passed")


if __name__ == "__main__":
    main()
