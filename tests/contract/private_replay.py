"""Local reprocessing needs no export grant and must rebuild the inputs."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from client import Client, rights, service
from motion import check, raw, recipe, schema


def verify(c, path, v, r):
    preview, headers = c.call("POST", path + "/preview")
    assert preview["version"] == v["id"] and preview["recipe"] == recipe
    assert preview["cache"] is False and preview["originalBytes"] == len(raw)
    c.post(path, {}, expected=412, match='"invalid"')
    c.post(path, dict(version="other"), expected=422, match=headers["ETag"])
    key = uuid.uuid4().hex

    def submit(_):
        return c.post(path, {}, match=headers["ETag"], expected=202, key=key)

    with ThreadPoolExecutor(5) as pool:
        jobs = list(pool.map(submit, range(20)))
    assert len({j["id"] for j in jobs}) == 1
    replayed = c.wait(jobs[0])
    assert replayed["id"] != r["id"]
    assert replayed["result"]["hashes"] == r["result"]["hashes"]
    assert replayed["verification"]["state"] == "exact match"
    assert replayed["verification"]["cache"] is False
    check(v, replayed, 0)
    return replayed


def main():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-private-") as temp:
        data = Path(temp) / "library"
        with service(data) as (host, code, _):
            c = Client(host, code)
            policy = dict(rights, results=False, metadata=False, rows=False, originals=False)
            d = c.dataset("Restricted study", policy)
            v = c.upload(d, raw, schema)
            r = c.fit(v, recipe)
            base = "/runs/" + r["id"]
            for mode in ["receipt", "recipe", "full"]:
                c.post(base + "/exports/preview", dict(mode=mode, audience="lab"), expected=403)
            path = base + "/replays"
            Client(host).post(path + "/preview", expected=401)
            other = c.dataset("Another study")
            scope = dict(datasets=[other], expires=int(time.time()) + 300)
            for scopes, status in [
                (["run:create", "run:read", "data:read", "methods:read"], 404),
                (["run:read", "methods:read"], 403),
            ]:
                grant = c.post("/clients", dict(scope, grants=scopes))
                Client(host, bearer=grant["token"]).post(path + "/preview", expected=status)
            verify(c, path, v, r)
        with service(data, fresh=False) as (host, code, _):
            c = Client(host, code)
            assert not v["material"]["id"]  # the exact path reads raw bytes
            verify(c, path, v, r)
            source = data / "objects" / v["raw"]["id"]
            source.chmod(0o600)
            source.write_bytes(raw.replace(b"4,8", b"4,7"))
            response = c.post(path + "/preview", expected=422)
            assert response["error"]["code"] == "CORRUPT"
            assert not any((data / "scratch").iterdir())
    print("Private replay, denied exports, access, retries, restart and damaged originals passed")


if __name__ == "__main__":
    main()
