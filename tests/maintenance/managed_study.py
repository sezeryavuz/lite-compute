"""Verify a separately paired, synthetic private library over mutual TLS."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import http.client
import json
import os
import ssl
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from client_workflow import Client, assay, assay_schema, clean, exercise
from comparisons import welch
from domain import close, references
from motion import check, raw, recipe, schema


def owner(origin, folder):
    u = urlsplit(origin)
    assert (
        u.scheme == "https"
        and u.hostname
        and not u.username
        and not u.password
        and origin == "https://" + u.netloc
    )
    tr = folder / "transport"
    tls = ssl.create_default_context(cafile=str(tr / "server.crt"))
    link = http.client.HTTPSConnection(u.netloc, context=tls, timeout=8)
    try:
        link.request("GET", "/readyz")
        link.getresponse()
    except (ssl.SSLError, ConnectionResetError, http.client.RemoteDisconnected):
        pass
    else:
        raise AssertionError("Missing client certificate accepted")
    finally:
        link.close()
    tls.load_cert_chain(tr / "client.crt", tr / "client.key")
    denied = Client(u.netloc, context=tls)
    denied.get("/datasets", expected=401)
    denied.headers["X-Forwarded-Proto"] = "https"
    denied.get("/session", expected=403)
    denied.headers = {"Origin": "https://unexpected.invalid"}
    denied.get("/session", expected=403)
    return Client(u.netloc, (folder / "owner-once").read_text(), context=tls)


def methods(c):
    s = c.get("/session")
    enabled = sorted(s["methods"])
    assert all(not name.startswith(("tukey@", "games_howell@")) for name in enabled)
    assert "ols1@1.0.0" in enabled and welch["method"] in enabled
    return len(enabled), hashlib.sha256(json.dumps(enabled).encode()).hexdigest()


def studies(c, revision):
    d = c.dataset("Synthetic motion and correction")
    parent = ""
    records = []
    for i, b in enumerate([raw, raw.replace(b"4,8", b"4,9")]):
        v = c.upload(d, b, schema, parent)
        parent = v["id"]
        path = "/versions/" + parent
        _, headers = c.call("POST", path + "/preview", recipe)
        key = uuid.uuid4().hex
        job = c.post(path + "/jobs", recipe, match=headers["ETag"], expected=202, key=key)
        # Client.call closes the connection before returning. Stay disconnected
        # through completion, then reattach and check the submission key.
        time.sleep(2)
        found = c.get("/jobs/" + job["id"])
        assert found["state"] == "succeeded"
        same = c.post(path + "/jobs", recipe, match=headers["ETag"], expected=202, key=key)
        assert job["id"] == same["id"]
        r = c.wait(found)
        check(v, r, i)
        assert r["result"]["estimates"]["slope"]["value"] == ["2/1", "11/5"][i]
        records.append(r)
    assert len(c.get("/jobs?dataset=" + d)["items"]) == 2
    assert c.get("/runs/" + records[0]["id"] + "/compare?with=" + records[1]["id"])["sampleEdits"] == [
        dict(record=5, column="c2", before="8", after="9")
    ]
    src = c.upload(c.dataset("Synthetic assay"), assay, assay_schema())
    table = c.transform(src, clean)
    assert [x["changed"] for x in table["table"]["quality"]["history"]] == [[6], [5]]
    r = c.fit(table, welch)
    e = r["result"]["estimates"]
    assert r["result"]["counts"] == {"total": 10, "selected": 9, "used": 7}
    assert e["estimate"] == 2 and e["unit"] == "mg/L" and e["direction"] == "B minus A"
    assert "SMALL_N" in r["result"]["warnings"]
    close([e["statistic"], e["df"], e["se"], e["p"], *e["interval"]], references["welch"])
    records.append(r)
    assert all(r["environment"]["build"] == revision for r in records)
    return {r["id"]: hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest() for r in records}


def resume(c, records):
    for rid, digest in records.items():
        r = c.get("/runs/" + rid)
        assert hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest() == digest
        path = "/runs/" + rid + "/replays"
        _, h = c.call("POST", path + "/preview")
        fresh = c.wait(c.post(path, {}, match=h["ETag"], expected=202))
        assert fresh["verification"]["state"] == "exact match"
        assert fresh["result"]["hashes"] == r["result"]["hashes"]


def main():
    os.umask(0o077)
    mode, exe, origin, private, revision = sys.argv[1:]
    folder = Path(private).resolve()
    evidence = folder / "synthetic.json"
    c = owner(origin, folder)
    n, signature = methods(c)
    assert n == 29 and signature == "a01e94a20c0d759d2ac656c109738784eaaf4a112e1887c135e07fd191d0012d"
    print("Available methods", n, signature, flush=True)
    if mode == "create":
        assert not evidence.exists()
        runs = studies(c, revision)
        env = c.get("/runs/" + next(iter(runs)))["environment"]
        assert env["os"] == "linux" and len(env["binary"]) == 64
        with evidence.open("x") as f:
            json.dump(dict(records=runs, methods=signature, revision=revision, environment=env), f)
        print("Motion, correction, grouped assay and disconnected jobs passed", flush=True)
    elif mode == "resume":
        state = json.loads(evidence.read_bytes())
        assert state["revision"] == revision and state["methods"] == signature
        resume(c, state["records"])
        print("Three stored runs and fresh replays verified", flush=True)
    elif mode == "clients":
        print(
            "Client study",
            exercise(c, Path(exe).resolve(), origin, transport=folder / "transport"),
            flush=True,
        )
    else:
        raise ValueError("Unknown test")


if __name__ == "__main__":
    main()
