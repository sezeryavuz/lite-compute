"""Bearer, browser and cross-library access regressions using synthetic studies."""

# SPDX-License-Identifier: Apache-2.0
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from client import Client, lab, rights
from comparisons import welch
from motion import check, raw, recipe, schema
from transform import assay, assay_schema, clean


def main():
    with lab() as a, lab() as other:
        title = "Synthetic client study"
        secret = a.dataset("Outside scope")
        outside = a.upload(secret, raw, schema)
        grants = [
            "catalog:read",
            "methods:read",
            "dataset:create",
            "data:read",
            "data:write",
            "run:create",
            "run:read",
            "run:cancel",
            "export:result",
            "export:data",
        ]
        scope = dict(grants=grants, datasets=[], expires=int(time.time()) + 120)
        a.post("/clients", dict(scope, grants=["data:write"]), expected=403)
        a.post("/clients", dict(scope, grants=["owner"]), expected=403)
        a.post("/clients", dict(scope, expires=int(time.time()) - 1), expected=422)
        restricted = a.dataset("Restricted rows", dict(rights, rows=False))
        a.post("/clients", dict(scope, datasets=[restricted]), expected=403)
        issued = a.post("/clients", scope)
        token = issued["token"]
        b = Client(a.host, bearer=token)
        Client(other.host, bearer=token).get("/datasets", expected=401)
        Client(a.host, bearer=a.headers["Cookie"].split("=")[1]).get("/datasets", expected=401)
        fake = Client(a.host)
        fake.headers["Cookie"] = "lc_session=" + token
        fake.get("/datasets", expected=401)
        assert b.get("/datasets")["items"] == []
        b.get("/clients", expected=403)
        b.get("/settings/providers", expected=403)
        b.post("/providers/zenodo/previews", dict(term="synthetic"), expected=403)
        b.get("/versions/" + outside["id"], expected=404)
        b.post("/datasets/" + secret + "/drafts", raw, expected=404)
        b.post("/datasets/" + secret + "/revoke", expected=403)
        b.post("/datasets", dict(title=title, rights=dict(rights, rows=False)), expected=403)
        first = uuid.uuid4().hex

        def create(_):
            return b.post("/datasets", dict(title=title, rights=rights), key=first)["id"]

        with ThreadPoolExecutor(10) as pool:
            ids = list(pool.map(create, range(20)))
        assert len(set(ids)) == 1
        d = ids[0]
        assert [row["id"] for row in b.get("/datasets")["items"]] == [d]
        seen = a.get("/clients")
        assert seen["items"][0]["datasets"] == [d] and token not in json.dumps(seen)
        v = b.upload(d, raw, schema)
        r = b.fit(v, recipe)
        check(v, r, 0)
        check(v, b.replay(v, b.export(r)), 0)
        assert b.get("/runs?dataset=" + secret)["items"] == []
        raw_b = b.upload(b.dataset("Concentration"), assay, assay_schema())
        prepared = b.transform(raw_b, clean)
        assert b.fit(prepared, welch)["result"]["estimates"]["estimate"] == 2
        second = Client(a.host, bearer=a.post("/clients", dict(scope, datasets=[d]))["token"])
        second.get("/versions/" + prepared["id"], expected=404)
        _, review = b.call("POST", "/versions/" + v["id"] + "/preview", recipe)
        second.post("/versions/" + v["id"] + "/jobs", recipe, match=review["ETag"], expected=412)
        for query in ("?offset=x", "?offset=-1", "?limit=0", "?limit=201", "?limit=1&limit=1"):
            b.get("/methods" + query, expected=422)
        assert len(b.get("/methods?offset=1&limit=2")["items"]) == 2
        a.call("DELETE", "/clients/" + issued["client"]["id"])
        b.post("/datasets", dict(title=title, rights=rights), key=first, expected=401)
        assert second.get("/versions/" + v["id"])["id"] == v["id"]
        a.post("/datasets/" + d + "/revoke")
        second.get("/versions/" + v["id"], expected=404)
        print("Scoped import, Welch, exact replay, cross-workspace isolation and withdrawal passed")


if __name__ == "__main__":
    main()
