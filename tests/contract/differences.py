"""One-factor interventions and integrity checks with disposable measurements."""

# SPDX-License-Identifier: Apache-2.0
import tempfile
import time
from pathlib import Path

from client import Client, service
from motion import raw, recipe, schema


def main():
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-compare-") as tmp:
        folder = Path(tmp) / "test"
        with service(folder) as (host, code, _):
            c = Client(host, code)
            dataset = c.dataset("Motion")
            v = c.upload(dataset, raw, schema)
            base = c.fit(v, recipe)

            def compare(second, **opts):
                return c.get("/runs/" + base["id"] + "/compare?with=" + second["id"], **opts)

            assert not compare(base)["differences"]
            lexical = c.fit(c.upload(dataset, raw.replace(b"4,8", b"4,+8.0"), schema, v["id"]), recipe)
            assert compare(lexical)["differences"] == ["raw"]
            units = dict(schema, columns=[schema["columns"][0], dict(schema["columns"][1], unit="cm")])
            change = c.fit(c.upload(dataset, raw, units, v["id"]), recipe)
            result = compare(change)
            assert result["first"] == "units" and "raw" not in result["differences"]
            assert result["before"]["slope"]["unit"] == "m/s"
            assert result["after"]["slope"]["unit"] == "cm/s"
            assert result["lineage"][0][0]["typed"] == result["lineage"][1][0]["typed"]
            corrected_cm = c.fit(c.upload(dataset, raw.replace(b"4,8", b"4,900"), units, v["id"]), recipe)
            unit_report = compare(corrected_cm)["rowChanges"]
            assert unit_report["skipped"] == [dict(column="c2", reason="unit")]
            assert unit_report["changed"] == 0 and unit_report["edits"] == []
            subset = dict(recipe, where=[dict(recipe["where"][0], bounds=["1", "5"])])
            reduced = c.fit(v, subset)
            result = compare(reduced)
            assert result["first"] == "predicate" and "used" in result["differences"]
            assert result["exclusions"][1]["outside"] == [1, 7]
            assert result["counts"][1]["used"] == 4
            summary = c.fit(v, dict(method="summary@1.0.0", y="c2", missing="available_cases"))
            result = compare(summary)
            assert "method" in result["differences"] and result["methods"][1] == "summary@1.0.0"
            read = c.post(
                "/clients", dict(grants=["run:read"], datasets=[dataset], expires=int(time.time()) + 180)
            )
            Client(host, bearer=read["token"]).get(
                "/runs/" + base["id"] + "/compare?with=" + change["id"], expected=403
            )
            # No row edits means the content check must not depend on a typed difference.
            (folder / "objects" / v["raw"]["id"]).write_bytes(raw.replace(b"4,8", b"4,9"))
            assert compare(lexical, expected=503)["error"]["code"] == "STORAGE"
    print("Changed bytes, units, selection, method, restricted rows and corrupted source tested")


if __name__ == "__main__":
    main()
