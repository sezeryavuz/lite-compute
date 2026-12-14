# SPDX-License-Identifier: Apache-2.0
"""Exercise the two text inspectors as well as the full locked reader."""

import json

from client import lab
from formats import col


def quoted(c, d):
    # Four rows on six physical lines after the header. Only the first
    # label uses CRLF internally. Whitespace, tabs and quotes are data.
    labels = [' A\r\nB\t"µ" ', ' A\nB\t"µ" ', "", None]
    expected = [[str(i), s] for i, s in enumerate(labels, 1)]
    digest = "594b58145ef2d433017e22af4332e5c3fc7ad528de0f79503bcb4d209fca7880"
    changed = "8daae633f5153433a9c215dfff42b1d45e2d552312b00b2b4092de9d46f4098e"
    columns = [col("n", "int64", unit="1"), col("label", "text", nulls=["NA"])]
    events = [dict(n=i, label=s) for i, s in enumerate(labels, 1)]
    text = [
        "n,label\r\n",
        '1," A\r\nB\t""µ"" "\r\n',
        '2," A\nB\t""µ"" "\r\n',
        '3,""\r\n',
        "4,NA\r\n",
    ]
    sources = {
        "csv": "".join(text).encode(),
        "tsv": "".join(text).replace(",", "\t").encode(),
        "json": json.dumps(events).encode(),
        "jsonl": "\r\n".join(json.dumps(event) for event in events).encode(),
    }

    def records(v):
        return c.get("/versions/" + v["id"] + "/records")["items"]

    for fmt, body in sources.items():
        delimited = fmt in ("csv", "tsv")
        positions = [[2, 3], [4, 5], [6, 6], [7, 7]] if delimited else [[i, i] for i in range(1, 5)]
        draft = c.post("/datasets/" + d + "/drafts", body)
        preview = c.post("/drafts/" + draft["id"] + "/inspect", dict(format=fmt))["inspection"]
        assert preview["sample"] == ([*expected[:3], ["4", "NA"]] if delimited else expected)
        assert preview["quality"]["spans"] == positions
        schema = dict(format=fmt, columns=columns)
        root = c.upload(d, body, schema)
        assert root["table"]["typed"] == digest and root["table"]["sample"] == expected
        page = records(root)
        assert [r["values"] for r in page] == expected
        assert [r["span"] for r in page] == positions
        if delimited:
            assert root["table"]["quality"]["multiline"] == 2
        if fmt == "csv":
            again = c.transform(root, [dict(op="project", columns=["n", "label"])])
            assert again["table"]["typed"] == digest
            assert [r["values"] for r in records(again)] == expected
            where = [dict(column="label", op="eq", value=labels[0])]
            run = c.fit(again, dict(method="norm@1.0.0", x="n", where=where, floatReview=True))
            assert run["result"]["counts"] == dict(total=4, selected=1, used=1)
            assert run["result"]["estimates"]["value"] == 1
            full = c.export(run)
            assert full[0]["source-01.csv"] == body
            assert c.replay(again, full)["result"]["hashes"] == run["result"]["hashes"]
            revised = body.replace(b" A\r\nB", b" A\nB")
            other = c.upload(d, revised, schema, parent=root["id"])
            assert other["table"]["typed"] == changed
            assert records(other)[0]["values"] == ["1", labels[1]]

    # A literal CR is valid in JSON when escaped. A raw one cannot
    # separate records in CSV, TSV or JSONL.
    for raw in ["\r", "a\rb", "\r\n\r\n"]:
        body = json.dumps([{"label": raw}]).encode()
        v = c.upload(d, body, dict(format="json", columns=[col("label", "text")]))
        assert records(v)[0]["values"] == [raw]
    for fmt in ("csv", "tsv"):
        for body in [b'label\r\n"a\rb"\r\n', b"label\ra\r"]:
            c.upload(d, body, dict(format=fmt, columns=[col("label", "text")]), bad="BLANK_OR_CR")
    print("Quoted first record, exact CRLF and LF, typed values, source locations and replay passed")


def run(c):
    d = c.dataset("Character boundaries")
    quoted(c, d)

    def inspect(body, fmt, code=None):
        u = c.post("/datasets/" + d + "/drafts", body)
        r = c.post(
            "/drafts/" + u["id"] + "/inspect",
            dict(format=fmt),
            expected=413 if code == "FIELD_SIZE" else 422 if code else 200,
        )
        if code:
            assert r["error"]["code"] == code, r["error"]
            return r["error"]
        return r["inspection"]

    for fmt in ("jsonl", "json"):

        def render(*rows):
            if fmt == "json":
                return b"[\n" + b",\n".join(rows) + b"]\n"
            return b"\r\n".join(rows) + b"\r\n"

        key = lambda i: "f" + str(i)
        valid = json.dumps({"value": r'{ "escaped\" : \\\\ [ ] }' + "é" * 4}, ensure_ascii=False).encode()
        s = dict(format=fmt, columns=[col("value", "text")])
        equal = c.upload(d, render(valid), s)
        assert equal["table"]["sample"] == [[json.loads(valid)["value"]]]
        for line, code in [
            (b'{"value":[1]}', "NESTED"),
            (b'{"value":' + b"[" * 5000 + b"]" * 5000 + b"}", "NESTED"),
            (b'{"value":1,"value":2}', "DUPLICATE_KEY"),
            (b'{"value":Infinity}', "NONFINITE"),
            (b'{"value":"\\ud800"}', "ENCODING"),
            (b'{"value":true,}', "SYNTAX"),
            (b'{"' + "é".encode() * 129 + b'":42}', "HEADER"),
            (b'{"value":"' + b"x" * (1048576 + 1) + b'"}', "FIELD_SIZE"),
            (json.dumps({key(i): i for i in range(129)}).encode(), "WIDTH"),
        ]:
            body = render(valid, line)
            assert inspect(body, fmt, code)["records"] == [2]
            err = c.upload(d, body, s, bad=code)["error"]
            assert err["records"] == [2], err
        widest = render(json.dumps({key(i): i for i in range(128)}).encode())
        proposal = inspect(widest, fmt)
        assert len(proposal["proposal"]["columns"]) == 128
        cap = render(b'{"value":"' + "é".encode() * 524288 + b'"}')
        proposal = inspect(cap, fmt)
        assert proposal["proposal"]["columns"][0]["type"] == "text"
        assert proposal["quality"]["clipped"] == 1
        full = c.upload(d, cap, s)
        assert full["table"]["rows"] == 1 and full["table"]["quality"]["decoded"] == 1048580

    for bad in (b'{"value":1}\r{"value":2}\n', b'{"value":1}\r'):
        inspect(bad, "jsonl", "BLANK_OR_CR")
    inspect(b'{"value":1}\r\n\n', "jsonl", "BLANK_RECORD")
    inspect(b"x\n1\ry\n", "csv", "BLANK_OR_CR")
    print(
        "Flat JSON and JSONL, escapes, duplicates, depth, width, UTF-8, clipping and line endings passed"
    )


if __name__ == "__main__":
    with lab() as c:
        run(c)
