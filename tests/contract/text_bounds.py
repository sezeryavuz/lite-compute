# SPDX-License-Identifier: Apache-2.0
"""Exercise the two text inspectors as well as the full locked reader."""

import json

from client import lab
from formats import col


def run(c):
    d = c.dataset("Character boundaries")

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
