"""Synthetic clients may share only the reviewed guest connection and its ledger."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
import time
import uuid
from pathlib import Path

from client import Client, rights, service
from interface import Checked

profile = "/settings/providers"
zen = profile + "/zenodo"
online = "/providers/zenodo"
preview = online + "/previews"
searches = online + "/searches"
query = dict(operation="search", term="synthetic", size=10, page=1)
read = ["provider:discover"]
transfer = read + ["provider:fetch", "data:read", "data:write"]


def check():
    with (
        tempfile.TemporaryDirectory(prefix="lite-compute-dev-scope-") as tmp,
        service(Path(tmp) / "library", extra=("--simulate-providers",)) as (host, code, _),
    ):
        owner = Client(host, code)
        until = int(time.time()) + 300
        rights_file = dict(rights, fetch=True, version="10.0000/example.1", source="Zenodo")
        target = owner.dataset("Approved destination", rights_file)
        protected = owner.dataset("Unrelated", rights_file)

        def issue(grants, datasets=(), expected=201):
            result = owner.post(
                "/clients", dict(grants=grants, datasets=datasets, expires=until), expected=expected
            )
            if expected == 201:
                assert set(result) == {"client", "token"}
                assert set(result["client"]) == {"owner", "id", "datasets", "grants", "expires"}
                return Checked(host, bearer=result["token"]), result["client"]["id"]

        issue(read, expected=403)
        owner.post(zen + "/connect", dict(confirm=True))
        issue(["provider:fetch"], expected=403)
        issue(read + ["provider:fetch"], [target], 403)
        issue(transfer, expected=403)
        viewer, viewid = issue(read)
        writer, _ = issue(transfer, [target])
        for user in (viewer, writer):
            user.get(profile, expected=403)
            user.post(zen + "/tests/preview", expected=403)
            user.post(preview, dict(operation="test"), expected=403)
            user.post(zen + "/disconnect", expected=403)
            user.post(zen + "/reset", expected=403)
            user.get("/clients", expected=403)
            user.get(online + "/records/1", expected=404)
            user.get("/datasets", expected=403)
        ready = writer.post(preview, query)
        assert "capacity" not in ready
        assert owner.get(profile)["usage"]["metadata"] == 0
        request = dict(query, confirmation=ready["confirmation"])
        viewer.post(searches, request, expected=412)
        key = uuid.uuid4().hex
        results = writer.post(searches, request, key=key)
        assert set(results["budget"]) == {
            "currency",
            "payable",
            "localRemaining",
            "providerRemaining",
            "earliestMs",
        }
        assert results["budget"]["localRemaining"]["metadata"] == 39
        assert results["budget"]["payable"] == 0
        sid = results["searchId"]
        record = results["results"][0]
        another = dict(query, searchId=sid, page=2)
        viewer.post(preview, another, expected=422)
        for mismatch in (dict(size=2), dict(term="changed"), dict(page=3)):
            writer.post(preview, dict(another, **mismatch), expected=422)
        follow = writer.post(preview, another)
        assert follow["searchRemaining"] == 3
        time.sleep(2.55)
        page = writer.post(searches, dict(another, confirmation=follow["confirmation"]))
        assert page["page"] == 2 and page["searchId"] == sid
        writer.post(preview, another, expected=422)
        lookup = dict(operation="lookup", recordId=record["recordId"])
        # Omitting a known search ID cannot bypass the four-attempt ceiling.
        confirm = writer.post(preview, lookup)
        assert confirm["searchRemaining"] == 2
        writer.headers["X-Confirmation"] = confirm["confirmation"]
        time.sleep(1.3)
        details = writer.get(online + "/records/1")
        assert details["record"] == record
        del writer.headers["X-Confirmation"]
        fetch = dict(
            operation="file",
            recordId=record["recordId"],
            dataset=target,
            file=record["files"][0],
            versionDoi=record["versionDoi"],
            metadataDigest=record["metadataDigest"],
        )
        viewer.post(preview, fetch, expected=403)
        writer.post(preview, dict(fetch, dataset=protected), expected=404)
        writer.post(preview, dict(fetch, file=dict(fetch["file"], size=1)), expected=422)
        writer.post(preview, dict(fetch, metadataDigest="0" * 64), expected=422)
        reviewed = writer.post(preview, fetch)
        assert reviewed["searchRemaining"] == 1
        assert reviewed["metadataAttempts"] == reviewed["fileTransfers"] == 1
        time.sleep(1.3)
        draft = writer.post(
            "/datasets/" + target + "/fetches", dict(fetch, confirmation=reviewed["confirmation"])
        )
        assert draft["dataset"] == target
        limited = writer.post(preview, lookup)
        assert limited["searchRemaining"] == 0
        writer.headers["X-Confirmation"] = limited["confirmation"]
        time.sleep(1.3)
        problem = writer.get(online + "/records/1", expected=429)
        del writer.headers["X-Confirmation"]
        assert problem["error"]["code"] == "SEARCH_LIMIT" and "usage" not in problem["budget"]
        assert set(problem["budget"]) == set(results["budget"])
        state = owner.get(profile)
        assert state["usage"]["metadata"] == 4 and state["usage"]["transfers"] == 1
        owner.call("DELETE", "/clients/" + viewid)
        viewer.post(preview, query, expected=401)
        old = writer.post(preview, query)
        owner.post(zen + "/disconnect")
        writer.post(searches, request, expected=403, key=key)
        owner.post(zen + "/connect", dict(confirm=True))
        writer.post(searches, dict(query, confirmation=old["confirmation"]), expected=403)
        writer.post(preview, query, expected=403)
        assert owner.get(profile)["usage"] == state["usage"]
        owner.headers["Submission-Id"] = uuid.uuid4().hex
        owner.post(zen + "/credentials", dict(secret=uuid.uuid4().hex))
        issue(read, expected=403)
        assert owner.get(profile)["usage"] == state["usage"]
        print(
            "Discovery, scoped transfer, four shared debits, private settings, revocation and generation change passed"
        )


if __name__ == "__main__":
    check()
