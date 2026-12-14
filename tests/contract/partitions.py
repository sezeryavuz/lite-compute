# SPDX-License-Identifier: Apache-2.0
"""Reproduce row and payload cut points across parsing and rematerialization."""

import json
from pathlib import Path

from client import lab
from formats import col

expected = json.loads((Path(__file__).parents[1] / "science" / "partitions.json").read_text())
short = b"y\n"
wide = (b"x" * (1048576 - 4)) + b"\n"
accent = "é".encode() * 1022 + b"\n"
sources = {
    "rows": short * 8193,
    "bytes": wide * 8 + short,
    "utf8": accent * 4096 + short,
    "one-over": accent * 4095 + b"a" * 2045 + b"\n" + short,
}


def run(c):
    d = c.dataset("Typed partitions")
    schema = dict(format="csv", columns=[col("value", "text")])
    for name, body in sources.items():
        version = c.upload(d, b"value\n" + body, schema)
        table = version["table"]
        ref = expected[name]
        quality = table["quality"]
        assert table["rows"] == ref["rows"] and table["typed"] == ref["hash"], name
        assert quality["chunks"] == 2
        assert quality["partitionEnds"] == ref["ends"] and quality["partitionBytes"] == ref["bytes"]
        assert sum(quality["partitionBytes"]) == quality["decoded"]
        if name == "one-over":
            result = c.transform(version, [dict(op="project", columns=["value"])])
            assert result["table"]["typed"] == ref["hash"]
            assert result["table"]["quality"]["partitionEnds"] == [4095, 4097]
            records = c.get("/versions/" + version["id"] + "/records?offset=4094&limit=3")["items"]
            assert [r["ordinal"] for r in records] == [4095, 4096, 4097]
            assert records[-1]["values"] == ["y"]
    print("8192 records, 8 MiB, exact UTF-8 boundaries, one byte over and projected digest passed")


if __name__ == "__main__":
    with lab() as c:
        run(c)
