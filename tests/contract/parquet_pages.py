# SPDX-License-Identifier: Apache-2.0
"""Page envelopes, codecs, expansion and explicit clock and scale review."""

import subprocess
import sys
import tempfile
from pathlib import Path

from client import lab
from formats import col
from parquet_files import fixture


def check_pages(c):
    d = c.dataset("Independent page fixtures")
    columns = [col("x", "int64", unit="s")]
    schema = dict(format="parquet", columns=columns)
    expected = c.upload(d, b"x\n-2\n4\n", dict(format="csv", columns=columns))["table"]["typed"]
    for v2 in (False, True):
        for compressed in (False, True):
            raw = fixture(v2=v2, compressed=compressed)
            t = c.upload(d, raw, schema)["table"]
            assert t["typed"] == expected and t["sample"] == [["-2"], ["4"]]
            q = t["quality"]
            assert q["pages"] == q["checkedPages"] == q["rowGroups"] == 1
            assert q["pageBytes"] == q["valueBytes"] == 8 and q["dictionaryPages"] == 0
            assert q["physical"][0]["signed"] is True and q["physical"][0]["bits"] == 32

    for kw in [
        dict(corrupt=True),
        dict(external=True),
        dict(encrypted=True),
        dict(v2=True, nulls=1),
        dict(v2=True, def_bytes=9),
        dict(v2=True, compressed=True, corrupt=True),
        dict(v2=True, compressed=True, broken=True),
        dict(compressed=True, payload=7),
        dict(compressed=True, payload=9),
        dict(payload=7),
        dict(payload=16777217),
        dict(signedness=18),
        dict(offset=1),
        dict(adjust=1),
        dict(dictionary=True, extra=1),
        dict(dictionary=True, dictionary_entries=3),
    ]:
        c.upload(d, fixture(**kw), schema, bad="PARQUET_STRUCTURE")
    schema = dict(format="parquet", columns=[col("x", "text")])
    valid = c.upload(d, fixture(text_bytes=16 * 1048576), schema)["table"]
    assert valid["rows"] == 32 and valid["quality"]["pageBytes"] == 16777216
    assert valid["quality"]["partitionEnds"] == [16, 32]
    c.upload(d, fixture(text_bytes=16777217), schema, bad="PARQUET_STRUCTURE")
    print("16 MiB page accepted and one byte over refused")
    print("Four independent Parquet pages and 16 structural and integrity refusals passed", flush=True)


def check_writers(c):
    d = c.dataset("Flat physical values")
    env = Path(sys.argv[1]).resolve().parent / "python/bin/python3"
    with tempfile.TemporaryDirectory(prefix="lite-compute-dev-page-") as tmp:
        # Only fixed synthetic queries are run by this disposable input writer.
        subprocess.run(
            [
                env,
                "-IB",
                "-c",
                """
import _duckdb as db
con=db.connect(config={'threads':1,'autoload_known_extensions':False,'autoinstall_known_extensions':False})
for codec in ('snappy','zstd','gzip','brotli','lz4_raw','uncompressed'):
    con.execute("COPY (SELECT i::UTINYINT AS u, (i*0.001)::DECIMAL(18,3) AS mm, 's' AS k,"
                " TIMESTAMPTZ '2025-03-01 00:00:00+00:00' AS ts FROM range(64) t(i))"
                " TO '"+codec+".parquet' (FORMAT PARQUET, PARQUET_VERSION v2, COMPRESSION "+codec+")")
con.execute("COPY (SELECT repeat('a', 1024) AS x FROM range(16384)) TO 'large.parquet' (FORMAT PARQUET)")
con.execute("COPY (SELECT (i%4)::VARCHAR AS x FROM range(4096) t(i)) TO 'dictionary.parquet' (FORMAT PARQUET)")
con.execute("COPY (SELECT TIMESTAMP '2024-12-01 00:00:00' AS x) TO 'local.parquet' (FORMAT PARQUET)")
""",
            ],
            cwd=tmp,
            check=True,
        )

        def data(key):
            return (Path(tmp) / (key + ".parquet")).read_bytes()

        cols = [
            col("u", "int64", unit="1"),
            col("mm", "decimal", unit="mm", scale=3),
            col("k", "text"),
            col("ts", "timestamp", format="RFC3339"),
        ]
        hashes = set()
        for codec in ("snappy", "zstd", "gzip", "brotli", "lz4_raw", "uncompressed"):
            v = c.upload(d, data(codec), dict(format="parquet", columns=cols))
            t = v["table"]
            assert t["rows"] == 64
            physical = t["quality"]["physical"]
            assert physical[0]["signed"] is False and physical[0]["bits"] == 8
            assert physical[1]["scale"] == 3 and physical[1]["precision"] == 18
            assert physical[2]["kind"] == "UTF-8" and physical[3]["tick"] == "us"
            assert t["sample"][1] == ["1", "0.001", "s", "2025-03-01T00:00:00+00:00"]
            hashes.add(t["typed"])
        assert len(hashes) == 1
        schema = dict(format="parquet", columns=[col("x", "text")])
        q = c.upload(d, data("dictionary"), schema)["table"]["quality"]
        assert q["dictionaryPages"] == 1 and q["valueBytes"] == 4096
        denied = c.upload(d, data("large"), schema, bad="EXPANSION")["error"]
        assert denied["records"][0] == len(data("large")) * 100 // 1024 + 1
        c.upload(d, data("local"), schema, bad="PARQUET_STRUCTURE")
    print("Six compression settings, signedness, scale, UTC, dictionary reuse and expansion limit passed")


if __name__ == "__main__":
    with lab() as c:
        check_pages(c)
        check_writers(c)
