"""A correct transfer checksum is insufficient evidence for a usable draft."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
import time
import uuid
from pathlib import Path

from client import rights, service
from interface import Checked


def main():
    settings = "/settings/providers"
    online = "/providers/zenodo"
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-quarantine-") as tmp:
        db = Path(tmp) / "library"
        with service(db, extra=("--simulate-providers",)) as (host, code, _):
            c = Checked(host, code)
            c.post(settings + "/zenodo/connect", dict(confirm=True))
            action = dict(operation="lookup", recordId="2")
            preview = c.post(online + "/previews", action)
            c.headers["X-Confirmation"] = preview["confirmation"]
            record = c.get(online + "/records/2")["record"]
            del c.headers["X-Confirmation"]
            assert record["versionDoi"] == "10.0000/example.2"
            grant = dict(rights, source="Zenodo", version=record["versionDoi"], fetch=True)
            dataset = c.dataset("Ambiguous columns", grant)
            action = dict(
                operation="file",
                recordId=record["recordId"],
                dataset=dataset,
                file=record["files"][0],
                versionDoi=record["versionDoi"],
                metadataDigest=record["metadataDigest"],
            )
            approval = c.post(online + "/previews", action)
            assert c.get(settings)["usage"]["metadata"] == 1
            time.sleep(1.32)
            base = "/datasets/" + dataset
            key = uuid.uuid4().hex
            for repeat in (False, True):
                result, headers = c.call(
                    "POST",
                    base + "/fetches",
                    dict(**action, confirmation=approval["confirmation"]),
                    expected=422,
                    key=key,
                )
                assert result["error"]["code"] == "FILE_FORMAT"
                assert ("Idempotency-Replayed" in headers) is repeat
                assert "Location" not in headers
                assert c.get(base + "/drafts")["items"] == []
                assert c.get(base + "/versions")["items"] == []
                state = c.get(settings)
                assert state["lastCode"] == "FILE_FORMAT"
                usage = state["usage"]
                assert usage["metadata"] == 2
                assert usage["transfers"] == 1 and usage["pending"] == 0
                assert usage["bytes"] == record["files"][0]["size"]
                space = c.get("/storage")
                assert not any(space["queue"].values())
                for field in ("objects", "drafts", "reserved", "scratchReserved", "unreferenced"):
                    assert space["usage"][field] == 0
                for folder in ("objects", "staging", "scratch"):
                    assert not any((db / folder).iterdir())
        with service(db, fresh=False) as (host, code, _):
            c = Checked(host, code)
            usage = c.get(settings)["usage"]
            assert usage["metadata"] == 2 and usage["transfers"] == 1 and not usage["pending"]
            assert c.get(base + "/drafts")["items"] == []
    print("quarantine rejected ambiguous headers, retained one debit and left no payload")


if __name__ == "__main__":
    main()
