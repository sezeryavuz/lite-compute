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


def schema_width(c):
    d = c.dataset("First width boundary")
    cols = [col(f"measure{i}", "text") for i in range(129)]
    raw = (",".join(x["name"] for x in cols[:128]) + "\n" + ",".join(["a"] * 128) + "\n").encode()
    draft = c.post("/datasets/" + d + "/drafts", raw)
    path = "/drafts/" + draft["id"]
    accepted = dict(format="csv", columns=cols[:128])
    excessive = dict(accepted, columns=cols)
    for bad in [dict(accepted, columns=[]), dict(excessive, format="other")]:
        result, _ = c.call("PUT", path + "/schema", bad, expected=422)
        assert result["error"]["code"] == "INVALID_REQUEST"
    checked, headers = c.call("PUT", path + "/schema", accepted)
    assert len(checked["table"]["schema"]["columns"]) == 128
    for mode in ["", "respond-async"]:
        if mode:
            c.headers["Prefer"] = mode
        try:
            failure, _ = c.call("PUT", path + "/schema", excessive, expected=422)
        finally:
            c.headers.pop("Prefer", None)
        err = failure["error"]
        assert (
            err["code"] == "WIDTH" and "129 columns" in err["message"] and "allows 128." in err["message"]
        )
        assert "measure" not in err["message"]
        current, h = c.call("GET", path)
        assert current == checked and h["ETag"] == headers["ETag"]
    v = c.post("/datasets/" + d + "/versions", dict(draft=draft["id"]), match=headers["ETag"])
    assert v["table"]["typed"] == checked["table"]["typed"]
    print("Accepted 128 columns, refused 129 twice and preserved the original review")


def scaled_data(c):
    # Keep all comparisons on characters and integers. These two versions
    # differ by two units of 10^-38 in the reading of specimen 003.
    d = c.dataset("Small increments")
    schema = dict(format="csv", columns=[col("sample", "id"), col("n", "decimal", unit="m", scale=38)])
    versions = []
    for sign in ("-", ""):
        raw = f"sample,n\n001,0\n002,1e-7\n003,{sign}1e-38\n004,1e-38\n"
        v = c.upload(d, raw.encode("ascii"), schema, versions[0]["id"] if versions else "")
        expected = [
            ["001", "0." + "0" * 38],
            ["002", "0." + "0" * 6 + "1" + "0" * 31],
            ["003", sign + "0." + "0" * 37 + "1"],
            ["004", "0." + "0" * 37 + "1"],
        ]
        assert v["table"]["sample"] == expected
        versions.append(v)
    recipe = dict(method="profile@1.0.1", columns=["n"], design=dict(kind="unknown", unitKey="sample"))
    return versions, [c.fit(v, recipe) for v in versions]


def scaled_reads(c, versions, runs):
    for v in versions:
        page = c.get("/versions/" + v["id"] + "/records")
        assert [r["values"] for r in page["items"]] == v["table"]["sample"]
    changes = c.get("/runs/" + runs[0]["id"] + "/compare?with=" + runs[1]["id"])["rowChanges"]
    assert changes["changed"] == 1 and not changes["truncated"] and len(changes["edits"]) == 1
    edit = changes["edits"][0]
    assert (edit["column"], edit["record"], edit["otherRecord"]) == ("n", 3, 3)
    unit = "0." + "0" * 37 + "1"
    assert (edit["before"], edit["after"]) == ("-" + unit, unit)


def all_scales(c):
    fields = [col(f"d{i}", "decimal", scale=i, unit="m") for i in range(39)]

    def fixed(n, scale):
        digits = str(abs(n)).zfill(scale + 1)
        return ("-" if n < 0 else "") + (digits[:-scale] + "." + digits[-scale:] if scale else digits)

    # Smallest signed quantum, zero, trailing zero and both 38-digit limits.
    values = [0, 1, -1, 10, 10**38 - 1, 1 - 10**38]
    expected = [[fixed(n, s) for s in range(39)] for n in values]
    csv = "\n".join([",".join(f["name"] for f in fields), *(",".join(row) for row in expected)]) + "\n"
    v = c.upload(c.dataset("Decimal scale"), csv.encode("ascii"), dict(format="csv", columns=fields))
    assert v["table"]["sample"] == expected
    read = lambda table: c.get("/versions/" + table["id"] + "/records")["items"]
    assert [r["values"] for r in read(v)] == expected
    w = c.transform(v, [dict(op="sort", keys=["d38"], descending=True)])
    perm = sorted(range(len(values)), key=values.__getitem__, reverse=True)
    assert [(r["left"], r["values"]) for r in read(w)] == [([i + 1], expected[i]) for i in perm]
    versions, runs = scaled_data(c)
    scaled_reads(c, versions, runs)
    repeated = c.replay(versions[1], c.export(runs[1]))
    assert repeated["result"]["hashes"] == runs[1]["result"]["hashes"]
    print(
        "All 39 fixed-point scales, six values, reordering, a last-place edit and offline replay passed"
    )


def main():
    with lab() as c, tempfile.TemporaryDirectory(prefix="lite-compute-dev-format-") as tmp:
        schema_width(c)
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
            draft = c.post("/datasets/" + d + "/drafts", data)
            peek = c.post("/drafts/" + draft["id"] + "/inspect", dict(format=fmt))
            assert peek["validated"] is False and "table" not in c.get("/drafts/" + draft["id"])
            first, second = peek["inspection"]["proposal"]["columns"]
            assert first["type"] == "id" and first["name"] == "key"
            # 1.0e-8 carries one more fractional place than 1e-8. A suggestion
            # preserves it. The explicitly reviewed scale-8 values agree below.
            proposed_scale = 9 if fmt == "csv" else 8
            assert (
                second["type"] == "decimal" and second["scale"] == proposed_scale and "unit" not in second
            )
            assert peek["inspection"]["sample"][0][0] == "001"
            v = c.upload(d, data, dict(format=fmt, columns=cols))
            assert v["table"]["sample"] == [["001", "0.00000001"], ["002", None]]
            # A reader must return the reviewed fixed-point spelling,
            # including when a Decimal object would print an exponent.
            page = c.get("/versions/" + v["id"] + "/records")
            assert [r["values"] for r in page["items"]] == [["001", "0.00000001"], ["002", None]]
            typed.add(v["table"]["typed"])
        assert len(typed) == 1
        print("cross-format", next(iter(typed)))
        all_scales(c)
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
        late = c.post("/datasets/" + d + "/drafts", b"key,n\n" + b"002,1.2\n" * 12 + b"003,2.04\n")
        route = "/drafts/" + late["id"]
        peek = c.post(route + "/inspect", dict(format="csv"))["inspection"]
        proposed = peek["proposal"]
        assert len(peek["sample"]) == 12 and proposed["columns"][1]["scale"] == 1
        proposed["columns"][1]["unit"] = "s"
        error, _ = c.call("PUT", route + "/schema", proposed, expected=422)
        assert error["error"]["code"] == "PRECISION" and "table" not in c.get(route)
        proposed["columns"][1]["scale"] = 2
        fixed, _ = c.call("PUT", route + "/schema", proposed)
        assert fixed["table"]["rows"] == 13
        draft = c.post("/datasets/" + d + "/drafts", b'{}\n{"x":null}\n{"x":""}\n')
        peek = c.post("/drafts/" + draft["id"] + "/inspect", dict(format="jsonl"))["inspection"]
        assert peek["quality"]["absent"] == [[1, 1]] and peek["sample"] == [[None], [None], [""]]
        assert peek["quality"]["possibleTokens"] == [[""]]
        motion = c.post("/datasets/" + d + "/drafts", b"time,distance\n0,0\n1,2\n2,4\n")
        p = c.post("/drafts/" + motion["id"] + "/inspect", dict(format="csv@1.0.0"))
        assert p["inspection"]["sample"][-1] == ["2", "4"] and not p["validated"]
        c.post("/drafts/" + motion["id"] + "/inspect", dict(format="xlsx"), expected=422)
        text = dict(format="jsonl", columns=[col("x", "text")], missingKeys=True)
        t = c.upload(d, b'{}\n{"x":null}\n{"x":""}\n', text)["table"]
        assert t["quality"]["missing"] == [dict(absent=1, null=1)]
        assert t["sample"] == [[None], [None], [""]]
        long_record = b"x\n" + b"R" * 270000 + b"\nexample\n"
        long_version = c.upload(d, long_record, dict(format="csv", columns=[col("x", "text")]))
        assert long_version["table"]["rows"] == 2 and not long_version["table"]["sample"]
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
