"""Share one file pool across two prior confirmations without buying an extra refresh."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
import time
import uuid
from pathlib import Path

from client import rights, service
from interface import Checked
from provider_access import online, preview, profile, transfer, zen


def trial(library, reason):
    with service(library, extra=("--simulate-providers",)) as (host, code, _):
        owner = Checked(host, code)
        destination = owner.dataset(
            "File window", dict(rights, source="Zenodo", fetch=True, version="10.0000/example.1")
        )
        status, h = owner.call("GET", profile)
        # Either the second whole file exceeds the payload by exactly
        # one byte, or an earlier transfer used the final attempt.
        size = len(b"key,reading\n001,8\n002,9\n")
        setting = {"bytes24h": 2 * size - 1} if reason == "BYTE_LIMIT" else {"transfers24h": 1}
        owner.call("PUT", zen + "/limits", dict(status["requested"], **setting), match=h["ETag"])
        owner.post(zen + "/connect", dict(confirm=True))
        issue = owner.post(
            "/clients",
            dict(grants=transfer, datasets=[destination], expires=int(time.time()) + 300),
            expected=201,
        )
        client = Checked(host, bearer=issue["token"])
        requests = []
        for actor in (owner, client):
            token = actor.post(preview, dict(operation="lookup", recordId="1"))["confirmation"]
            actor.headers["X-Confirmation"] = token
            record = actor.get(online + "/records/1")["record"]
            del actor.headers["X-Confirmation"]
            assert record["files"][0]["size"] == size
            action = dict(
                operation="file",
                recordId="1",
                dataset=destination,
                file=record["files"][0],
                versionDoi=record["versionDoi"],
                metadataDigest=record["metadataDigest"],
            )
            accepted = actor.post(preview, action)
            requests.append(dict(action, confirmation=accepted["confirmation"]))
            time.sleep(1.3)
        path = "/datasets/" + destination + "/fetches"
        owner.post(path, requests[0], expected=202)
        time.sleep(1.3)
        before = owner.get(profile)["usage"]
        assert before["metadata"] == 3 and before["transfers"] == 1 and before["bytes"] == size
        key = uuid.uuid4().hex
        for retry in (False, True):
            result, headers = client.call("POST", path, requests[1], key=key, expected=429)
            assert result["error"]["code"] == reason and "usage" not in result.get("budget", {})
            assert (headers.get("Idempotency-Replayed") == "true") == retry
            assert owner.get(profile)["usage"] == before
        client.post(path, requests[1], expected=412)
        assert owner.get(profile)["usage"] == before
        print(reason, "late refusal, repeated status, no extra lookup or payload", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-transfer-") as tmp:
        for reason in ("BYTE_LIMIT", "TRANSFER_LIMIT"):
            trial(Path(tmp) / reason, reason)
