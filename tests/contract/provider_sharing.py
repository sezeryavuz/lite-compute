"""Sharing acquisition details requires separate intent and catalogue access."""

# SPDX-License-Identifier: Apache-2.0
import json
import shutil
import tempfile
import time
import uuid
from copy import deepcopy
from pathlib import Path

from client import Client, rights, service, sha
from interface import Checked
from provider_access import profile, zen
from provider_metadata import acquire, spec
from replay import encode

sample = b"key,reading\n001,8\n002,9\n"
policy = dict(rights, source="Zenodo", fetch=True, version="10.0000/example.1")
recipe = dict(method="profile@1.0.1", columns=["reading"], design=dict(kind="unknown", unitKey="key"))
join = [dict(op="join", keys={"key": "key"}, how="left", cardinality="1:1", prefix="ref_")]


def publish(c, run, mode, expected):
    path = "/runs/" + run["id"] + "/exports"
    plain = dict(mode=mode, audience="lab")
    intent = dict(plain, fileReceipts=True)
    original, old = c.call("POST", path + "/preview", plain)
    assert "fileReceipts" not in original
    explicit = c.post(path + "/preview", dict(plain, fileReceipts=False))
    assert explicit == original
    proposed, reviewed = c.call("POST", path + "/preview", intent)
    assert proposed == dict(original, fileReceipts=expected)
    assert old["ETag"] != reviewed["ETag"]
    for action, wrong in [(plain, reviewed), (intent, old)]:
        c.post(path, action, match=wrong["ETag"], expected=412)
    key = uuid.uuid4().hex
    out = c.post(path, intent, match=reviewed["ETag"], key=key)
    assert c.post(path, intent, match=reviewed["ETag"], key=key) == out
    c.post(path, plain, match=reviewed["ETag"], key=key, expected=409)
    assert proposed == out["manifest"]
    base = "/exports/" + out["id"]
    raw = c.get(base + "/manifest", raw=True)
    assert raw == encode(proposed)
    digest = sha(raw) + "  manifest.json\n"
    files = {"manifest.json": raw}
    for part in proposed["parts"]:
        name = part["label"]
        data = c.get(base + "/parts/" + name, raw=True)
        assert part["bytes"] == len(data) and part["sha256"] == sha(data)
        assert b"metadataDigest" not in data
        files[name] = data
        digest += sha(data) + "  " + name + "\n"
    assert digest.encode() == c.get(base + "/parts/checksums.sha256", raw=True)
    return base, (files, digest)


def change(bundle, edit):
    files, sums = bundle
    manifest = json.loads(files["manifest.json"])
    edit(manifest["fileReceipts"])
    altered = encode(manifest)
    return {**files, "manifest.json": altered}, sha(altered) + sums[64:]


def negative(c, v, bundle):
    corrupt = [
        lambda a: a.reverse(),
        lambda a: a[0].update(source=0),
        lambda a: a[1].update(source=1),
        lambda a: a[1].update(source=3),
        lambda a: a[1].update(source=4),
        lambda a: a[0].update(bytes=0),
        lambda a: a[0].update(bytes=128 * 2**20 + 1),
        lambda a: a[0].update(bytes=len(sample) - 1),
        lambda a: a[0].update(sha256="0" * 64),
        lambda a: a[0]["origin"].update(fileKey="../example.csv"),
        lambda a: a[0]["origin"].update(fileKey="example.bin"),
        lambda a: a[0]["origin"].update(versionDoi="10.0000/other"),
        lambda a: a[0]["origin"].update(recordId="0"),
        lambda a: a[0]["origin"].update(metadataDigest="z" * 64),
        lambda a: a[0]["origin"].update(checksum="sha256:" + "0" * 64),
        lambda a: a[0]["origin"].update(checksum="md5:xyz"),
    ]
    for edit in corrupt:
        c.replay(v, change(bundle, edit), "CORRUPT")
    for member in ["contact", "url", "searchId", "token"]:
        bad = change(bundle, lambda a: a[0]["origin"].update({member: "forbidden"}))
        c.replay(v, bad, "INVALID_REQUEST")
    # Even a valid-looking edit must not compare equal with the saved
    # acquisition evidence of another verified transfer.
    altered = change(bundle, lambda a: a[1]["origin"].update(recordId="2"))
    c.replay(v, altered, "DIFFERENT")
    print(len(corrupt) + 5, "inconsistent packages refused with recalculated manifest digests")


def issue(owner, d, catalog):
    grants = ["data:read", "run:read", "export:result", "export:data"]
    if catalog:
        grants.append("catalog:read")
    request = dict(grants=grants, datasets=d, expires=int(time.time()) + 120)
    return Client(owner.host, bearer=owner.post("/clients", request)["token"])


def sender(root):
    with service(root, extra=("--simulate-providers",)) as (host, code, _):
        owner = Checked(host, code)
        owner.post(zen + "/connect", dict(confirm=True))
        items, receipts = [], []
        for index in (1, 2):
            target = owner.dataset("Measurement " + str(index), policy)
            draft, origin = acquire(owner, owner, target)
            _, headers = owner.call("PUT", "/drafts/" + draft["id"] + "/schema", spec)
            version = owner.post(
                "/datasets/" + target + "/versions", dict(draft=draft["id"]), match=headers["ETag"]
            )
            assert version["origin"] == origin
            items.append(version)
            receipts.append(dict(source=index, bytes=len(sample), sha256=sha(sample), origin=origin))
        v = owner.transform(items[0], join, items[1]["id"])
        run = owner.fit(v, recipe)
        path = "/runs/" + run["id"] + "/exports/preview"
        sender_id = run["id"]
        totals = owner.get(profile)["usage"]
        assert totals["transfers"] == 2 and totals["metadata"] == 4
        both = [v["dataset"] for v in items]
        exporter = issue(owner, both, False)
        with_catalog = issue(owner, both, True)
        for mode in ("recipe", "full", "receipt"):
            intent = dict(mode=mode, audience="lab", fileReceipts=True)
            old, _ = exporter.export(run, mode)
            assert b"metadataDigest" not in b"".join(old.values())
            exporter.post(path, intent, expected=422 if mode == "receipt" else 403)
            if mode == "receipt":
                owner.post(path, intent, expected=422)
                continue
            shared = with_catalog.post(path, intent)
            assert shared["fileReceipts"] == receipts
        base, full = publish(owner, run, "full", receipts)
        recipe_base, portable = publish(owner, run, "recipe", receipts)
        for suffix in ("/manifest", "/parts/recipe.json", "/parts/checksums.sha256", "/bundle"):
            exporter.get(base + suffix, expected=403)
        assert with_catalog.get(base + "/manifest")["fileReceipts"] == receipts
        assert "source-01.csv" not in portable[0] and "source-02.csv" not in portable[0]
        assert full[0]["source-01.csv"] == full[0]["source-02.csv"] == sample
        owner.replay(v, full)
        owner.replay(v, portable)
        negative(owner, v, full)
        assert owner.get(profile)["usage"] == totals
        print("Two joined inputs, restricted downloads, explicit inclusion and replay passed")
    # These closed, disposable copies allow either parent to be the
    # first and only withdrawal. No real installation is copied.
    other = shutil.copytree(root, root.with_name("second-withdrawal"))
    for directory, target in zip((root, other), both, strict=True):
        with service(directory, fresh=False) as (host, code, _):
            owner = Checked(host, code)
            for item in (base, recipe_base):
                assert owner.get(item + "/manifest")["fileReceipts"] == receipts
            assert owner.get("/runs/" + sender_id)["version"] == v["id"]
            owner.post("/datasets/" + target + "/revoke")
            for item in (base, recipe_base):
                owner.get(item + "/manifest", expected=404)
                owner.get(item + "/bundle", expected=404)
    return full, portable


def receiver(root, full, portable):
    with service(root) as (host, code, _):
        client = Checked(host, code)
        inputs = [client.upload(client.dataset(name, policy), sample, spec) for name in ("Left", "Right")]
        assert all("origin" not in item for item in inputs)
        joined = client.transform(inputs[0], join, inputs[1]["id"])
        for bundle in (full, portable):
            before = deepcopy(bundle)
            result = client.replay(joined, bundle)
            assert before == bundle
            assert "fileReceipts" not in json.loads(client.export(result)[0]["manifest.json"])
        assert not client.get(profile)["usage"]["transfers"]
        print("Fresh offline readers verified matching inputs without claiming a new acquisition")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-share-files-") as tmp:
        receiver(Path(tmp) / "local", *sender(Path(tmp) / "author"))
