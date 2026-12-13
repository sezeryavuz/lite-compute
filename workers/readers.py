# SPDX-License-Identifier: Apache-2.0
import csv
import datetime as dt
import json
import math
import re
from decimal import Decimal, localcontext

import parquet_guard
from common import MIB, Reject, identifier, need, unit
from units import valid_unit

csv.field_size_limit(MIB)
MISSING = object()
NUMBERS = ("int64", "decimal", "float64")
TYPES = ("text", "id", "category", "ordered", "bool", "date", "timestamp", *NUMBERS)
NUMBER = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE]([+-]?[0-9]{1,3}))?")


REASONS = {"structural", "not_applicable", "failed_measurement", "left_censored", "right_censored"}


def censored(c):
    return any(r in {"left_censored", "right_censored"} for r in c.get("nullReasons", {}).values())


def schema_check(schema, limits):
    cols = schema["columns"]
    need(0 < len(cols) <= limits["columns"], "WIDTH", "Review the profile column limit.")
    names = set()
    ids = set()
    for c in cols:
        name = c["name"]
        need(
            0 < len(name.encode()) <= 256 and "\x00" not in name and name not in names,
            "HEADER",
            "Supply distinct non-empty headers up to 256 bytes.",
        )
        need(identifier(c["id"]) and c["id"] not in ids, "COLUMN_ID", "Use distinct stable column IDs.")
        names.add(name)
        ids.add(c["id"])
        t = c["type"]
        tokens = c.get("nulls", [])
        need(t in TYPES and len(tokens) <= 64 and len(set(tokens)) == len(tokens))
        need(
            all(
                token in tokens and reason in REASONS
                for token, reason in c.get("nullReasons", {}).items()
            ),
            "NULL_REASON",
            "Each missingness reason must identify a reviewed token.",
            column=c["id"],
        )
        need(
            (t in NUMBERS or not unit(c))
            and (t == "decimal" or not c.get("scale"))
            and (t in ("category", "ordered") or not c.get("levels") and not c.get("reference"))
            and (t in ("date", "timestamp") or not c.get("format")),
            "COLUMN_OPTIONS",
            "Check fields specific to the declared column type.",
            column=c["id"],
        )
        if t in NUMBERS:
            need(valid_unit(unit(c)), "UNIT", "Choose a unit or explicitly declare 1.", column=c["id"])
        if t == "decimal":
            need(0 <= c.get("scale", 0) <= 38)
        if t in ("category", "ordered"):
            levels = c.get("levels", [])
            need(
                0 < len(levels) <= 10000
                and all(
                    isinstance(level, str) and len(level.encode()) <= MIB and "\0" not in level
                    for level in levels
                )
                and len(levels) == len(set(levels))
                and c.get("reference") in levels,
                "LEVELS",
                "Review levels and the reference category.",
            )
        if t in ("date", "timestamp"):
            need(
                c.get("format") == ("YYYY-MM-DD" if t == "date" else "RFC3339"),
                "DATE_FORMAT",
                "Specify YYYY-MM-DD or RFC3339 with an explicit offset.",
            )
    return cols


def lines(f):
    index = 0
    while True:
        b = f.readline(8 * MIB + 1)
        if not b:
            return
        index += 1
        need(
            len(b) <= 8 * MIB and b"\0" not in b,
            "RECORD",
            "Check record size and NUL bytes.",
            records=[index],
        )
        try:
            yield index, b.decode()
        except UnicodeDecodeError:
            raise Reject("ENCODING", "Use UTF-8.", records=[index]) from None


def delimited(f, sep, quality):
    # Validate quote placement independently of csv.reader, which otherwise
    # accepts a quote embedded in an unquoted value.
    token = re.compile('(?:[^"\\r\\n' + sep + ']*|"(?:[^"]|"")*")(?=' + sep + "|\\r?\\n\\Z|\\Z)")

    def stream():
        nonlocal size
        for i, line in lines(f):
            need("\r" not in line.removesuffix("\r\n"), "BLANK_OR_CR", "Use LF or CRLF.", records=[i])
            size += len(line.encode())
            need(size <= 8 * MIB, "RECORD_SIZE", "Record exceeds 8 MiB.", records=[i])
            fragments.append(line)
            yield line

    fragments = []
    size = 0
    reader = csv.reader(stream(), delimiter=sep, strict=True)
    prev = 0
    try:
        for row in reader:
            text = "".join(fragments)
            need(
                row,
                "BLANK_OR_CR",
                "Check blank records and line endings.",
                records=[prev + 1],
            )
            if '"' in text:
                pos = 0
                for _ in row:
                    m = token.match(text, pos)
                    need(m, "QUOTING", "Use double-quoted fields and doubled quotes.", records=[prev + 1])
                    pos = m.end() + 1
                need(pos - 1 == len(text.removesuffix("\n").removesuffix("\r")), "QUOTING")
            if prev + 1 != reader.line_num:
                quality["multiline"] = quality.get("multiline", 0) + 1
            yield row, [prev + 1, reader.line_num]
            prev = reader.line_num
            size = 0
            fragments.clear()
    except csv.Error:
        raise Reject("CSV", "Invalid quoting or oversized field.", records=[prev + 1]) from None


def pairs(values):
    obj = {}
    for key, v in values:
        need(key not in obj, "DUPLICATE_KEY", "A JSON key appears more than once.")
        obj[key] = v
    return obj


def bad_number(_):
    raise Reject("NONFINITE", "JSON numbers must be finite.")


# Look at JSONL structure before the general decoder can build any
# containers. A quoted bracket is data. Consume escaped pairs together.
STRUCTURE = re.compile(r'\\.|["{}\[\]:]')


def line_structure(line, i, width):
    need(line.strip(), "BLANK_RECORD", "Remove blank JSONL records explicitly.", records=[i])
    need("\r" not in line.removesuffix("\r\n"), "BLANK_OR_CR", "Use LF or CRLF.", records=[i])
    quoted = started = False
    columns = 0
    for token in STRUCTURE.finditer(line):
        t = token[0]
        if t == '"':
            quoted = not quoted
        elif not quoted and t in ("{", "["):
            need(t == "{" and not started, "NESTED", "Use one flat JSON object per line.", records=[i])
            started = True
        elif not quoted and t == ":":
            columns += 1
            need(columns <= width, "WIDTH", "Check the JSON record width.", records=[i])


def json_rows(f, fmt, width):
    dec = json.JSONDecoder(
        parse_int=str, parse_float=str, parse_constant=bad_number, object_pairs_hook=pairs
    )

    def decode(text, ordinal):
        try:
            obj = dec.decode(text)
            need(type(obj) is dict, "NESTED", "Use one flat object per observation.")
            for key, value in obj.items():
                need(0 < len(key.encode()) <= 256 and "\0" not in key, "HEADER")
                if isinstance(value, str):
                    need(len(value.encode()) <= MIB and "\0" not in value, "FIELD_SIZE")
            return obj
        except Reject as exc:
            raise Reject(exc.error["code"], exc.error["message"], records=[ordinal]) from None
        except UnicodeError:
            raise Reject("ENCODING", "Use valid Unicode scalar values.", records=[ordinal]) from None
        except json.JSONDecodeError:
            raise Reject("SYNTAX", "Check the JSON record syntax.", records=[ordinal]) from None

    if fmt == "jsonl":
        for i, line in lines(f):
            line_structure(line, i, width)
            yield decode(line, i), [i, i]
        return
    # Incremental top-level array. Each object is decoded once, without
    # converting numeric tokens to binary64 or reading the entire file.
    started = done = quoted = escaped = need_comma = False
    depth = ordinal = columns = 0
    buf = bytearray()
    while block := f.read(65536):
        for b in block:
            if depth:
                buf.append(b)
                need(len(buf) <= 8 * MIB, "RECORD_SIZE")
                if quoted:
                    if escaped:
                        escaped = False
                    elif b == 92:
                        escaped = True
                    elif b == 34:
                        quoted = False
                elif b == 34:
                    quoted = True
                elif b == 58:
                    columns += 1
                    need(columns <= width, "WIDTH", "Check the JSON record width.", records=[ordinal + 1])
                elif b == 125:
                    depth = columns = 0
                    ordinal += 1
                    yield decode(buf.decode(), ordinal), [ordinal, ordinal]
                    buf.clear()
                    need_comma = True
                else:
                    need(b not in (91, 123), "NESTED", "Use flat JSON objects.", records=[ordinal + 1])
            elif b in b" \t\r\n":
                continue
            elif not started:
                need(b == 91, "JSON_ARRAY")
                started = True
            elif not done and need_comma and b == 44:
                need_comma = False
            elif not done and not need_comma and b == 123:
                depth = 1
                buf.append(b)
            elif not done and need_comma and b == 93:
                done = True
            else:
                raise Reject("JSON_ARRAY", "Check array commas and object boundaries.")
    need(done, "JSON_ARRAY", "Check the final array delimiter.")


def records(db, path, schema, quality, limits):
    names = [c["name"] for c in schema["columns"]]
    fmt = schema["format"]
    need(
        fmt in ("csv", "tsv", "json", "jsonl", "parquet"),
        "FORMAT",
        "Choose CSV, TSV, flat JSON, JSONL or Parquet.",
    )
    if fmt == "parquet":
        quality.update(parquet_guard.check(path, limits))
        cur = db.execute("SELECT * FROM read_parquet(?, hive_partitioning=false)", [path])
        need([c[0] for c in cur.description] == names, "HEADER", "Check physical column names.")
        types = [str(c[1]) for c in cur.description]
        quality["logicalTypes"] = types
        need(
            all(
                "[" not in t
                and "STRUCT" not in t
                and "BLOB" not in t
                and (not t.startswith("TIMESTAMP") or "WITH TIME ZONE" in t)
                for t in types
            ),
            "PARQUET_TYPE",
            "Use flat scalar values and unambiguous instants.",
        )
        i = 0
        while rows := cur.fetchmany(512):
            for r in rows:
                i += 1
                yield [v.isoformat() if isinstance(v, dt.datetime) else v for v in r], [i, i]
        return
    with open(path, "rb") as f:
        magic = f.read(4)
        need(not magic.startswith((b"\x1f\x8b", b"PK\x03\x04", b"PAR1", b"BZh", b"\xfd7z")), "FORMAT")
        bom = magic.startswith(b"\xef\xbb\xbf")
        quality["bom"] = bom
        f.seek(3 if bom else 0)
        if fmt in ("csv", "tsv"):
            reader = delimited(f, "," if fmt == "csv" else "\t", quality)
            header, _ = next(reader, ([], None))
            need(names == header, "HEADER", "Review names and the explicit delimiter.")
            for r, span in reader:
                need(len(r) == len(names), "WIDTH", "Inconsistent field count.", records=[span[0]])
                yield r, span
        else:
            for obj, span in json_rows(f, fmt, limits["columns"]):
                need(
                    isinstance(obj, dict) and all(not isinstance(v, (list, dict)) for v in obj.values()),
                    "NESTED",
                    "Use flat objects.",
                )
                need(
                    obj.keys() <= set(names) and (schema.get("missingKeys") or set(names) == obj.keys()),
                    "SCHEMA_DRIFT",
                    "Review absent or new keys.",
                )
                yield [obj.get(name, MISSING) for name in names], span


def convert(value, c):
    t = c["type"]
    if isinstance(value, bool):
        value = "true" if value else "false"
    s = value.isoformat() if isinstance(value, dt.datetime) else str(value)
    if len(s.encode()) > MIB or "\x00" in s:
        raise Reject("FIELD_SIZE", "Fields must fit 1 MiB and contain no NUL.")
    if t in ("text", "id"):
        return s
    if t in ("category", "ordered"):
        need(s in c["levels"], "CATEGORY", "A level is outside the reviewed dictionary.")
        return s
    if t == "bool":
        need(s in ("true", "false"), "BOOLEAN", "Use true or false.")
        return s == "true"
    if t == "date":
        need(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s), "DATE")
        return dt.date.fromisoformat(s).isoformat()
    if t == "timestamp":
        need(
            re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])",
                s,
            )
            and not s.endswith("-00:00"),
            "TIMEZONE",
            "Review instant offset and precision.",
        )
        return dt.datetime.fromisoformat(s).astimezone(dt.timezone.utc).isoformat()
    if t == "int64":
        need(len(s) <= 20 and re.fullmatch("[+-]?[0-9]+", s), "INTEGER", "Use signed integer tokens.")
        n = int(s)
        need(-(1 << 63) <= n < 1 << 63, "OVERFLOW", "Use text or decimal to preserve the value.")
        return str(n)
    m = NUMBER.fullmatch(s) if len(s) <= 128 else None
    need(
        m and abs(int(m.group(1) or 0)) <= 308,
        "INVALID_DECIMAL",
        "Check finite ASCII numbers, censoring and locale.",
    )
    d = Decimal(s)
    if t == "float64":
        f = float(d)
        need(
            math.isfinite(f) and (not d or f != 0),
            "FLOAT_RANGE",
            "Overflow or underflow. Preserve as text.",
        )
        return f
    scale = c.get("scale", 0)
    with localcontext() as ctx:
        ctx.prec = 128
        n = d.scaleb(scale)
        need(
            n == n.to_integral_value() and abs(n) < 10**38,
            "PRECISION",
            "Increase scale or preserve as text.",
        )
        return format(d if d else Decimal(0), f".{scale}f")
