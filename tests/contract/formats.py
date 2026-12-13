# SPDX-License-Identifier: Apache-2.0
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from client import lab


def col(name, typ, **options):
    return dict(id=name, name=name, type=typ, **options)


def assay_schema():
    return dict(
        format="csv",
        columns=[
            col("sample", "id"),
            col("arm", "text"),
            col("level", "decimal", unit="mixed", nulls=["", "NA"]),
            col("unit", "text"),
            col("role", "text"),
        ],
    )


def main():
    with lab() as c, tempfile.TemporaryDirectory(prefix="lite-compute-dev-format-") as tmp:
        d = c.dataset("Data equivalence")
        cols = [col("key", "id"), col("n", "decimal", scale=8, unit="1", nulls=[""])]
        records = [{"key": "001", "n": 1e-8}, {"key": "002", "n": None}]
        paths = {
            "csv": b"key,n\r\n001,1.0e-8\r\n002,\r\n",
            "tsv": b"\xef\xbb\xbfkey\tn\n001\t0.00000001\n002\t\n",
            "json": json.dumps(records).encode(),
            "jsonl": b"\n".join(json.dumps(r).encode() for r in records),
        }
        runtime = Path(sys.argv[1]).resolve().parent / "python/bin/python3"
        subprocess.run(
            [
                runtime,
                "-IB",
                "-c",
                """
import _duckdb as db
conn=db.connect(config={'threads':1,'autoload_known_extensions':False,'autoinstall_known_extensions':False})
conn.execute("COPY (SELECT * FROM (VALUES ('001',.00000001::DECIMAL(9,8)),('002',null)) t(key,n)) TO 't.parquet' (FORMAT parquet)")
conn.execute("COPY (SELECT ['bad'] AS x) TO 'nested.parquet' (FORMAT parquet)")
""",
            ],
            cwd=tmp,
            check=True,
        )
        paths["parquet"] = (Path(tmp) / "t.parquet").read_bytes()
        typed = set()
        for fmt, data in paths.items():
            v = c.upload(d, data, dict(format=fmt, columns=cols))
            assert v["table"]["sample"] == [["001", "0.00000001"], ["002", None]]
            typed.add(v["table"]["typed"])
        assert len(typed) == 1
        print("cross-format", next(iter(typed)))
        bad = [
            ("csv", b"key,n\n\n", "BLANK_OR_CR"),
            ("csv", b'key,n\nab"c,3\n', "QUOTING"),
            ("csv", b"key,n\nabc,1e-9\n", "PRECISION"),
            ("csv", b"key,n\nabc,1e300\n", "PRECISION"),
            ("csv", b"key,n\nabc,1.234.567\n", "INVALID_DECIMAL"),
            ("csv", b"key,n\n\xff,1\n", "ENCODING"),
            ("csv", b"key,n\nxx,\x00\n", "RECORD"),
            ("csv", b"key,n\nabc,1,2\n", "WIDTH"),
            ("csv", b"PK\x03\x04data", "FORMAT"),
            ("json", b'[{"key":1,"key":2,"n":0}]', "DUPLICATE_KEY"),
            ("json", b'[{"key":1,"n":{}}]', "NESTED"),
            ("jsonl", b'{"key":"1","n":NaN}', "NONFINITE"),
            ("jsonl", b'{"key":"1"}', "SCHEMA_DRIFT"),
            ("parquet", (Path(tmp) / "nested.parquet").read_bytes(), "PARQUET_STRUCTURE"),
            ("parquet", b"PAR1\xff\xff\xff\xffPAR1", "PARQUET_STRUCTURE"),
        ]
        for fmt, data, code in bad:
            c.upload(d, data, dict(format=fmt, columns=cols), bad=code)
        text = dict(format="jsonl", columns=[col("x", "text")], missingKeys=True)
        t = c.upload(d, b'{}\n{"x":null}\n{"x":""}\n', text)["table"]
        assert t["quality"]["missing"] == [dict(absent=1, null=1)]
        assert t["sample"] == [[None], [None], [""]]
        dates = dict(
            format="csv",
            columns=[col("date", "date", format="YYYY-MM-DD"), col("utc", "timestamp", format="RFC3339")],
        )
        date = b"date,utc\n2024-02-29,2025-06-01T09:30:00-05:00\n"
        assert c.upload(d, date, dates)["table"]["sample"][0][1] == "2025-06-01T14:30:00+00:00"
        c.upload(d, date.replace(b"-05:00", b""), dates, bad="TIMEZONE")
        c.upload(d, date.replace(b"2024", b"2023"), dates, bad="INVALID_VALUE")
        integer = dict(format="csv", columns=[col("k", "id"), col("n", "int64", unit="1")])
        table = c.upload(d, b"k,n\n001,000123\n002,-00\n003,+9\n004,9007199254740993\n", integer)["table"]
        assert table["sample"] == [
            ["001", "123"],
            ["002", "0"],
            ["003", "9"],
            ["004", "9007199254740993"],
        ]
        assert table["quality"]["missing"] == [{}, {"largeInteger": 1}]
        for value in ["1_0", " 2", "²", "-", "١", "12.0", "00-00", "123456789012345678901"]:
            c.upload(d, ("k,n\n1," + value + "\n").encode(), integer, bad="INTEGER")
        c.upload(d, b"k,n\n1,9223372036854775808\n", integer, bad="OVERFLOW")
        integer["columns"][1]["nulls"] = ["000"]
        assert c.upload(d, b"k,n\n1,000\n2,0\n", integer)["table"]["sample"] == [["1", None], ["2", "0"]]
        print("parser controls", len(bad) + 12)


if __name__ == "__main__":
    main()
