"""Settings accept only an explicit whole replacement within JSON precision."""

# SPDX-License-Identifier: Apache-2.0
import sqlite3
import tempfile
from pathlib import Path

from client import service
from interface import Checked
from motion import check, raw, recipe, schema

profile = "/settings/providers"
put = profile + "/zenodo/limits"


def main():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-limits-") as tmp:
        root = Path(tmp) / "library"
        with service(root) as (host, code, _):
            c = Checked(host, code)
            before, headers = c.call("GET", profile)
            tag = headers["ETag"]
            prefs = before["requested"]
            for key in prefs:
                missing = dict(prefs)
                del missing[key]
                for invalid in (
                    missing,
                    dict(prefs, **{key: None}),
                    dict(prefs, **{key: 1 << 53}),
                    dict(prefs, **{key: -1}),
                ):
                    c.call("PUT", put, invalid, expected=422, match=tag)
            c.call("PUT", put, dict(prefs, unknown=1), expected=422, match=tag)
            c.call("PUT", put, dict(prefs, paceMs=86400001), expected=422, match=tag)
            status, current = c.call("GET", profile)
            assert status["requested"] == prefs and current["ETag"] == tag
            assert status["usage"] == before["usage"]
            assert status["effective"] == before["effective"]
            approved = dict(prefs, metadataAttempts24h=60, bytes24h=(1 << 53) - 1)
            state, headers = c.call("PUT", put, approved, match=tag)
            assert state["requested"] == approved
            assert state["effective"]["metadataAttempts24h"] == 40
            assert state["effective"]["bytes24h"] == 128 * 1024 * 1024
            assert headers["ETag"] != tag
            c.call("PUT", put, prefs, expected=412, match=tag)
        with service(root, fresh=False) as (host, code, _):
            c = Checked(host, code)
            after = c.get(profile)
            assert after["requested"] == approved and after["usage"] == before["usage"]
            assert not after["connected"] and not after["allowed"]
        with sqlite3.connect(root / "catalog.sqlite") as db:
            db.execute("INSERT INTO ledger VALUES ('sample','zenodo','file','',0,-1,'TRANSFER')")
        with service(root, fresh=False, extra=["--simulate-providers"]) as (host, code, _):
            c = Checked(host, code)
            state = c.get(profile)
            assert state["reason"] == "LEDGER" and not state["allowed"] and not state["connected"]
            assert state["usageKnown"] is False and state["providerRemaining"] == "unknown"
            assert all(state[k] == {} for k in ("localRemaining", "capacity", "usage", "earliestMs"))
            assert set(state["blocked"].values()) == {"LEDGER"} and state["payable"] == 0
            refused = c.post(profile + "/zenodo/connect", dict(confirm=True), expected=422)
            assert refused["error"]["code"] == "LEDGER"
            v = c.upload(c.dataset("Local study"), raw, schema)
            fit = c.fit(v, recipe)
            check(v, fit, 0)
            assert c.replay(v, c.export(fit))["verification"]["state"] == "exact match"
            assert c.get(profile)["reason"] == "LEDGER"
        print("Unverified accounting gives no allowance or reset, local replay passed")
    print("38 malformed preference replacements refused, exact upper value reopened within ceilings")


if __name__ == "__main__":
    main()
