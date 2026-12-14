# SPDX-License-Identifier: Apache-2.0
"""Simulation only. No live adapter transport is created."""

import http.client
import json
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from client import Client, rights, service


def rejects_before_upload(client, path, duplicate=False):
    # Send only headers, withhold the entire proposed value until acknowledged.
    stream = http.client.HTTPConnection(client.host, timeout=3)
    try:
        stream.putrequest("POST", "/api/v1" + path)
        for name, value in client.headers.items():
            stream.putheader(name, value)
        stream.putheader("Submission-Id", uuid.uuid4().hex)
        if duplicate:
            stream.putheader("Submission-Id", uuid.uuid4().hex)
        stream.putheader("Idempotency-Key", uuid.uuid4().hex)
        stream.putheader("Content-Type", "application/json")
        stream.putheader("Expect", "100-continue")
        stream.putheader("Content-Length", "128")
        stream.endheaders()
        with stream.sock.makefile("rb") as incoming:
            assert incoming.readline(256).split()[:2] == [b"HTTP/1.1", b"422" if duplicate else b"403"]
    finally:
        stream.close()


def main():
    settings = "/settings/providers"
    zen = settings + "/zenodo"
    root = "/providers/zenodo"
    canary = uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-provider-") as tmp:
        db = Path(tmp) / "library"
        with service(db, extra=("--simulate-providers",)) as (host, code, _):
            c = Client(host, code)
            assert c.get(settings)["usage"]["metadata"] == 0
            c.post(zen + "/connect", dict(confirm=True))
            preview = c.post(zen + "/tests/preview")
            key = uuid.uuid4().hex
            test = dict(confirmation=preview["confirmation"])
            assert c.post(zen + "/tests", test, key=key)["reachable"]
            assert c.post(zen + "/tests", test, key=key)["previousStatus"] == 200
            assert c.get(settings)["usage"]["metadata"] == 1
            rejects_before_upload(c, zen + "/credentials", duplicate=True)
            for invalid in (
                canary[:15],
                "x" * 513,
                canary + "\r",
                canary + "\n",
                canary + " ",
                canary + "é",
            ):
                c.headers["Submission-Id"] = uuid.uuid4().hex
                fail = c.post(zen + "/credentials", dict(secret=invalid), expected=422)
                assert fail["error"]["code"] == "PROFILE" and canary not in json.dumps(fail)
            state = c.get(settings)
            assert not state["credential"] and state["usage"]["metadata"] == 1
            c.headers["Submission-Id"] = uuid.uuid4().hex
            grant = c.post(zen + "/credentials", dict(secret=canary))
            assert canary not in json.dumps(grant)
            c.post(zen + "/credentials", dict(secret=canary + "X"), expected=409)
            c.headers["Submission-Id"] = uuid.uuid4().hex
            _, h = c.call("PUT", zen + "/credentials/" + grant["handle"], dict(secret=canary + "2"))
            assert "no-store" in h["Cache-Control"]
            c.call("DELETE", zen + "/credentials/" + grant["handle"], expected=404)
            c.post(zen + "/disconnect")
            c.post(zen + "/connect", dict(confirm=True))
            import time

            time.sleep(1.3)
            action = dict(operation="search", term="synthetic", page=1, size=10)
            preview = c.post(root + "/previews", action)
            results = c.post(root + "/searches", dict(**action, confirmation=preview["confirmation"]))
            rec = results["results"][0]
            assert results["nextPage"] == 2
            assert rec["title"] == "Synthetic measurements"
            assert rec["files"][0]["key"] == "example.csv"
            d = c.dataset(
                "Synthetic matching file",
                dict(rights, source="Zenodo", fetch=True, version=rec["versionDoi"]),
            )
            action = dict(
                operation="file",
                dataset=d,
                recordId=rec["recordId"],
                versionDoi=rec["versionDoi"],
                metadataDigest=rec["metadataDigest"],
                file=rec["files"][0],
                searchId=results["searchId"],
            )
            preview = c.post(root + "/previews", action)
            time.sleep(1.3)
            fetch_key = uuid.uuid4().hex

            def fetch(_):
                response, h = c.call(
                    "POST",
                    "/datasets/" + d + "/fetches",
                    dict(**action, confirmation=preview["confirmation"]),
                    expected=202,
                    key=fetch_key,
                )
                assert h["Location"] == "/api/v1/drafts/" + response["id"]
                return response

            with ThreadPoolExecutor(10) as pool:
                attempts = list(pool.map(fetch, range(20)))
            assert len({row["id"] for row in attempts}) == 1
            draft = attempts[0]
            schema = dict(
                format="csv",
                columns=[
                    dict(id="key", name="key", type="id"),
                    dict(id="reading", name="reading", type="int64", unit="1"),
                ],
            )
            u, h = c.call("PUT", "/drafts/" + draft["id"] + "/schema", schema)
            v = c.post("/datasets/" + d + "/versions", dict(draft=draft["id"]), match=h["ETag"])
            assert v["table"]["sample"] == [["001", "8"], ["002", "9"]]
            assert v["origin"]["metadataDigest"] == rec["metadataDigest"]
            status = c.get(settings)
            assert status["usage"]["metadata"] == 3 and status["usage"]["transfers"] == 1
            assert (
                status["transfer"]["received"]
                == status["transfer"]["expected"]
                == rec["files"][0]["size"]
            )
            assert status["capacity"]["metadata"]["remaining"] == 37
            assert status["effective"]["cacheMiB"] == 0
            c.post(
                "/datasets/" + d + "/fetches",
                dict(**action, confirmation=preview["confirmation"]),
                expected=410,
                key=fetch_key,
            )
            c.post(
                "/datasets/" + d + "/fetches",
                dict(action, recordId="2", confirmation=preview["confirmation"]),
                expected=409,
                key=fetch_key,
            )
            assert c.get(settings)["usage"] == status["usage"]
            assert canary not in json.dumps(status)
            old, h = c.call("GET", settings)
            limits = dict(old["requested"], metadataAttempts24h=2)
            status, _ = c.call("PUT", zen + "/limits", limits, match=h["ETag"])
            assert status["localRemaining"]["metadata"] == 0
        assert canary.encode() not in (db / "catalog.sqlite").read_bytes()
        with service(db, fresh=False) as (host, code, _):
            c = Client(host, code)
            status = c.get(settings)
            assert status["usage"]["metadata"] == 3 and not status["connected"]
            c.post(zen + "/connect", dict(confirm=True), expected=422)
            rejects_before_upload(c, zen + "/credentials")
            c.post(zen + "/credentials", dict(secret=uuid.uuid4().hex), expected=403)
            assert c.get(settings)["usage"] == status["usage"]
            assert c.get("/versions/" + v["id"])["raw"] == v["raw"]
        print("offline settings, key rotation, record selection, confirmed transfer and restart passed")


if __name__ == "__main__":
    main()
