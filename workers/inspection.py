"""Propose reversible interpretations from a bounded sample in the data worker."""

# SPDX-License-Identifier: Apache-2.0
import re
from decimal import Decimal
from itertools import islice

import parquet_guard
from common import MIB, need
from readers import MISSING, NUMBER, delimited, json_rows, records


def header(db, path, fmt, limits):
    if fmt == "parquet":
        parquet_guard.check(path, limits)
        return [
            c[0]
            for c in db.execute(
                "SELECT * FROM read_parquet(?, hive_partitioning=false) LIMIT 0", [path]
            ).description
        ]
    need(fmt in {"csv", "tsv", "json", "jsonl"}, "FORMAT")
    with open(path, "rb") as f:
        magic = f.read(4)
        need(not magic.startswith((b"\x1f\x8b", b"PK\x03\x04", b"PAR1", b"BZh", b"\xfd7z")), "FORMAT")
        f.seek(3 if magic.startswith(b"\xef\xbb\xbf") else 0)
        if fmt in ("csv", "tsv"):
            values, _ = next(delimited(f, "," if fmt == "csv" else "\t", {}), ([], None))
            return values
        keys = {}
        for row, _ in islice(json_rows(f, fmt, limits["columns"]), 12):
            need(
                type(row) is dict and all(not isinstance(v, (dict, list)) for v in row.values()), "NESTED"
            )
            for key in row:
                keys[key] = True
                need(len(keys) <= limits["columns"], "WIDTH")
        return list(keys)


def proposed(name, values):
    fields = [s for s in values if s not in (None, "", "NA", "N/A", "NaN", "NULL", ".")]
    if not fields:
        return dict(type="text")
    if (
        name.lower() in ("id", "sample", "subject", "participant", "identifier", "key")
        or name.lower().endswith("_id")
        or any(re.match("[+-]?0[0-9]", s) for s in fields)
    ):
        return dict(type="id")
    if all(s in ("true", "false") for s in fields):
        return dict(type="bool")
    if all(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s) for s in fields):
        return dict(type="date", format="YYYY-MM-DD")
    if all(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T.+(Z|[+-][0-9]{2}:[0-9]{2})", s) for s in fields):
        return dict(type="timestamp", format="RFC3339")
    if all(
        len(s) <= 20 and re.fullmatch("[+-]?[0-9]+", s) and -(1 << 63) <= int(s) < 1 << 63 for s in fields
    ):
        return dict(type="int64")
    if all(len(s) <= 128 and NUMBER.fullmatch(s) for s in fields):
        data = [Decimal(s) for s in fields]
        scale = max(0, max(-x.as_tuple().exponent for x in data))
        if scale <= 38 and all(x.adjusted() + scale < 38 for x in data):
            return dict(type="decimal", scale=scale)
    return dict(type="text")


def inspect(q, db, path):
    fmt = q["schema"]["format"]
    names = header(db, path, fmt, q["limits"])
    need(0 < len(names) <= q["limits"]["columns"], "WIDTH")
    need(
        len(set(names)) == len(names)
        and all(0 < len(n.encode()) <= 256 and "\x00" not in n for n in names),
        "HEADER",
        "Check unique non-empty headers and the 256-byte limit.",
    )
    quality = {}
    spec = dict(format=fmt, columns=[dict(name=n) for n in names], missingKeys=True)
    rows = []
    missing = []
    clipped = 0
    columns = [[] for _ in names]
    truncated = set()
    cap = min(256, max(8, 16384 // len(names)))
    spans = []
    for row, span in islice(records(db, path, spec, quality, q["limits"]), 12):
        sample = []
        spans.append(span)
        total = 0
        for j, v in enumerate(row):
            if v is None or v is MISSING:
                if v is MISSING:
                    missing.append([len(rows) + 1, j + 1])
                text = None
            else:
                text = str(v).lower() if type(v) is bool else str(v)
                length = len(text.encode())
                total += length
                need(length <= MIB and "\x00" not in text, "FIELD_SIZE", records=[span[0]])
                need(total <= 8 * MIB, "RECORD_SIZE", records=[span[0]])
            if text is not None and len(text) > cap:
                truncated.add(j)
                text = text[:cap] + "…"
                clipped += 1
            columns[j].append(text)
            sample.append(text)
        rows.append(sample)
    need(rows, "EMPTY", "At least one observation is required.")
    hints = []
    proposal = []
    for i, (name, values) in enumerate(zip(names, columns)):
        guess = dict(type="text") if i in truncated else proposed(name, values)
        proposal.append(dict(name=name, id=f"c{i + 1}", **guess))
        hints.append(sorted({s for s in values if s in ("", "NA", "N/A", "NaN", "NULL", ".")}))
    quality.update(absent=missing, spans=spans, clipped=clipped, possibleTokens=hints)
    return {"inspection": dict(proposal=dict(format=fmt, columns=proposal), sample=rows, quality=quality)}
