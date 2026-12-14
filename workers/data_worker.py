# SPDX-License-Identifier: Apache-2.0
"""Typed streaming normalization, fixed SQL templates and bounded projections."""

import csv
import datetime as dt
import decimal
import hashlib
import json
import os
from collections import Counter
from contextlib import nullcontext
from decimal import Decimal

import inspection
import precision
import provenance
from common import MIB, Reject, canonical, digest, exact_bits, need, unit, unknown_unit
from readers import MISSING, censored, convert, records, schema_check

TYPES = {
    "int64": "BIGINT",
    "float64": "DOUBLE",
    "date": "DATE",
    "timestamp": "TIMESTAMPTZ",
    "bool": "BOOLEAN",
}


def sql_type(c):
    if c["type"] == "decimal":
        return "DECIMAL(38,%d)" % c.get("scale", 0)
    return TYPES.get(c["type"], "VARCHAR")


def string(v):
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    if isinstance(v, Decimal) or type(v) is int:
        return str(v)
    return v


def display_value(v):
    # Records and change lists use the reviewed scale. str(Decimal) can
    # emit exponents even for zero. Keep the existing analytical inputs
    # and grouping key digests on their original serialization.
    return format(v, "f") if isinstance(v, Decimal) else string(v)


def sql_cols(cols):
    return ["f%d" % i for i in range(len(cols))]


def integer_row(raw, has_id):
    """Return unescaped canonical tokens, or defer the entire row."""
    if has_id:
        key = raw[0]
        if type(key) is not str or len(key) > 64 or not key.isascii() or not key.isdigit():
            return None
        tokens = [key]
        values = raw[1:]
    else:
        tokens = []
        values = raw
    for v in values:
        if type(v) is int and -(1 << 53) <= v <= 1 << 53:
            tokens.append(str(v))
        elif type(v) is str and len(v) <= 15 and v.isascii():
            if v.isdigit():
                tokens.append(v.lstrip("0") or "0")
            elif v.startswith("-") and v[1:].isdigit():
                tokens.append(str(int(v)))
            else:
                return None
        else:
            return None
    return tokens


def materialize(q, db, rows, schema, quality, derived=False):
    limits = q["limits"]
    cols = schema_check(schema, limits)
    has_id = cols[0]["type"] == "id"
    integers = all(c["type"] == "int64" for c in cols[int(has_id) :]) and not any(
        c.get("nulls") for c in cols
    )
    sample = []
    counts = [Counter() for _ in cols]
    chunks, ends, sizes = [], [], []
    h = hashlib.sha256(b"[")
    total = batch = sample_size = expanded = payload = 0

    def flush():
        nonlocal h, batch, payload
        h.update(b"]")
        chunks.append([len(chunks), batch, h.hexdigest()])
        ends.append(total)
        sizes.append(payload)
        h = hashlib.sha256(b"[")
        batch = payload = 0

    tmp = os.path.abspath("normalized.tsv")
    spans = []
    check_binary = any(c["type"] == "float64" for c in cols)
    checks = os.path.abspath("binary.tsv")
    with (
        open(tmp, "w", newline="", encoding="utf-8") as f,
        open(checks, "w", encoding="ascii") if check_binary else nullcontext() as audit,
    ):
        writer = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NOTNULL, lineterminator="\n")
        for i, (raw, span) in enumerate(rows, 1):
            need(i <= limits["rows"], "ROWS", "Reduce the number of observations before importing.")
            # This path only handles exact, short ASCII integers with no
            # possible null tokens. Everything else uses the scalar decoder.
            simple = integer_row(raw, has_id) if integers else None
            if simple is not None:
                typed = simple
                line = ('["' + '","'.join(typed) + '"]').encode("ascii")
            else:
                typed = []
                metadata = {}
                for k, (v, c) in enumerate(zip(raw, cols, strict=True)):
                    reason = None
                    if v is None:
                        reason = "null"
                    elif v is MISSING:
                        reason = "absent"
                    elif not derived and isinstance(v, str) and v in c.get("nulls", ()):
                        reason = "blank" if v == "" else "sentinel"
                    if reason:
                        counts[k][reason] += 1
                        if not derived:
                            label = (
                                c.get("nullReasons", {}).get(v, reason) if isinstance(v, str) else reason
                            )
                            metadata.setdefault("missing", []).append(
                                dict(column=k + 1, kind=reason, reason=label)
                            )
                        typed.append(None)
                        continue
                    try:
                        x = convert(v, c)
                        if c["type"] == "int64" and abs(int(x)) > 2**53:
                            counts[k]["largeInteger"] += 1
                        if c["type"] == "float64":
                            if precision.track(audit, k, i, v, x):
                                counts[k]["binaryRounding"] += 1
                        if c["type"] == "timestamp":
                            counts[k]["offsetToUTC"] += 1
                            if not derived:
                                metadata.setdefault("offsets", {})[c["id"]] = (
                                    "Z" if v.endswith("Z") else v[-6:]
                                )
                    except Reject as exc:
                        raise Reject(exc.error["code"], exc.error["message"], c["id"], [i]) from None
                    except (ValueError, OverflowError, decimal.InvalidOperation):
                        raise Reject(
                            "INVALID_VALUE", "Review precision, date and declared type.", c["id"], [i]
                        ) from None
                    typed.append(x)
                line = canonical(exact_bits(typed))
                if metadata:
                    span = {"span": span, **metadata}
            if derived and None in typed:
                span = provenance.links(span)
                missing = span.setdefault("missing", [])
                by_column = {m["column"] for m in missing}
                for index, value in enumerate(typed, 1):
                    if value is None and index not in by_column:
                        missing.append(dict(column=index, kind="null", reason="null"))
                missing.sort(key=lambda item: item["column"])
            need(len(line) <= 8 * MIB, "RECORD_SIZE")
            expanded += len(line)
            need(expanded <= limits["expanded"], "EXPANSION", "Decoded values exceed the profile limit.")
            # Count canonical row bytes, including quotes and UTF-8 escapes.
            # The surrounding array is hash framing only. Never split a row.
            if batch == 8192 or payload + len(line) > 8 * MIB:
                flush()
            if batch:
                h.update(b",")
            h.update(line)
            batch += 1
            payload += len(line)
            # A preview is always a prefix. Omitting a large record must not
            # relabel the next visible observation as an earlier ordinal.
            trace = canonical(span)
            need(len(trace) <= MIB, "LINEAGE_LIMIT")
            if i == len(sample) + 1 and i <= 12 and sample_size + len(line) + len(trace) <= 256 * 1024:
                sample.append(typed)
                spans.append(span)
                sample_size += len(line) + len(trace)
            writer.writerow([i, trace.decode(), *typed])
            total = i
            if i % 1024 == 0:
                need(
                    f.tell() + (audit.tell() if check_binary else 0) < limits["scratch"],
                    "SCRATCH",
                    "Reduce projected scratch use.",
                )
    need(total, "EMPTY", "At least one observation is required.")
    flush()
    need(
        os.stat(tmp).st_size + (os.stat(checks).st_size if check_binary else 0) < limits["scratch"],
        "SCRATCH",
    )
    if check_binary:
        quality["binary64Distinct"] = precision.check(db, checks, cols)
    if not derived and any(c["type"] == "timestamp" for c in cols):
        quality["timeBasis"] = (
            "RFC3339 numeric offset to UTC, microsecond resolution. No named time zone or zone database lookup."
        )
    quality.update(
        missing=counts,
        decoded=expanded,
        sampleSpans=spans,
        chunks=len(chunks),
        partitionEnds=ends,
        partitionBytes=sizes,
    )
    if derived and "history" in quality:
        quality["history"][-1].update(after=total, chunkDigest=digest(chunks))
    types = {
        **{"ordinal": "BIGINT", "ancestry": "VARCHAR"},
        **dict(zip(sql_cols(cols), map(sql_type, cols))),
    }
    # Column names and SQL types are generated, including all decimal scales.
    # The writer always separates records with LF. A quoted value can
    # contain CR or CRLF before the first separator. Disable inference
    # here so those characters stay inside the cell in every position.
    spec = "{" + ",".join("'%s':'%s'" % item for item in types.items()) + "}"
    db.execute(
        "COPY (SELECT * FROM read_csv(?, header=false, auto_detect=false, columns="
        + spec
        + r""", delim='\t', new_line='\n', quote='"', escape='"', allow_quoted_nulls=false, nullstr='',
                parallel=false, max_line_size=16777216, buffer_size=33554432))
                TO 'table.parquet' (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 8192)""",
        [tmp],
    )
    os.unlink(tmp)
    for i, c in enumerate(cols):
        if c["type"] == "float64" and counts[i]["binaryRounding"]:
            need(
                schema.get("floatReview"),
                "FLOAT_REVIEW",
                "Review binary64 rounding or preserve as decimal.",
                column=c["id"],
            )
    typed_hash = digest({"types": [c["type"] for c in cols], "chunks": chunks, "rows": total})
    if derived and "history" in quality:
        quality["history"][-1]["typed"] = typed_hash
        quality["lineage"] = "version-ordinals@1"
    return {"table": dict(rows=total, schema=schema, sample=sample, quality=quality, typed=typed_hash)}


def execute(q, db, source, right):
    schema = q["schema"]
    try:
        if q["action"] == "inspect":
            return inspection.inspect(q, db, source)
        # Read older labels without allowing their reuse in arithmetic.
        schema_check(schema, q["limits"], stored=q["action"] in ("records", "compare"))
        if q["action"] == "records":
            return provenance.page(q, db, source, display_value)
        if q["action"] == "validate":
            quality = {}
            rows = records(db, source, schema, quality, q["limits"])
            return materialize(q, db, rows, schema, quality)
        if q["action"] == "compare":
            return compare(q, db, source, right)
        if q["action"] == "transform":
            import transforms

            rows, output, quality = transforms.apply(q, db, source, right)
            return materialize(q, db, rows, output, quality, True)
        import population

        return population.project(q, db, source)
    except Reject:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise Reject("SYNTAX", "Check UTF-8, JSON syntax and depth.") from None
    except (OSError, MemoryError):
        raise Reject("RESOURCE_LIMIT", "Review memory, scratch and input sizes.") from None
    except Exception:
        raise Reject("TABLE", "Check table encoding, types, value ranges and resource limits.") from None


def incompatible(a, b):
    """Comparison never coerces identifiers or subtracts unlike measurements."""
    if (a["type"], a.get("scale", 0)) != (b["type"], b.get("scale", 0)):
        return "type"
    if a.get("unit") != b.get("unit"):
        return "unit"
    if a.get("levels", []) != b.get("levels", []) or a.get("reference") != b.get("reference"):
        return "categories"
    return None


def record_match(db, recipe, shared, sides):
    """Match complete, exact identities over the whole input, including excluded rows."""
    key, visit = recipe.get("key"), recipe.get("visit")
    if not key:
        return (), "ordinal"
    keys = (key, visit) if visit else (key,)
    if any(k not in shared for k in keys) or key == visit:
        return (), "incompatible"
    for _, schema, _ in sides:
        for k in keys:
            field = schema[k]
            if (
                recipe.get("unsafeKey")
                or field["type"] == "float64"
                or unit(field) == "mixed"
                or censored(field)
            ):
                return (), "unverified"
    for cols, schema, path in sides:
        # Physical names are generated from column positions. A native
        # tuple avoids delimiter collisions, casts and text normalization.
        missing = " OR ".join(unknown_unit(cols[k], schema[k]) for k in keys)
        field = cols[key] if not visit else f"row({cols[key]},{cols[visit]})"
        query = (
            f"SELECT count(*)=count(DISTINCT {field}) FILTER (WHERE NOT ({missing})) FROM read_parquet(?)"
        )
        if not db.execute(query, [path]).fetchone()[0]:
            return (), "non_unique"
    return keys, "unit_visit" if visit else "unique"


def changed_positions(db, paths, left, rhs, keys, shared):
    """Only ordinals and flags enter the sort. Values stay in the two files."""
    match = " AND ".join(f"l.{left[k]}=r.{rhs[k]}" for k in keys) or "l.ordinal=r.ordinal"
    join = " FROM read_parquet(?) l FULL JOIN read_parquet(?) r ON " + match
    found = []
    changed = 0
    # Bound the width of intermediate joins independently of the input width.
    # Distinctness uses each column's native type and includes null transitions.
    for start in range(0, max(1, len(shared)), 8):
        fields = shared[start : start + 8]
        flags = ["(l.ordinal IS DISTINCT FROM r.ordinal)" if not start else "false"]
        flags.extend(
            f"(l.ordinal IS NOT NULL AND r.ordinal IS NOT NULL AND l.{left[k]} IS DISTINCT FROM r.{rhs[k]})"
            for k in fields
        )
        expr = ",".join(f"{f} AS changed{n}" for n, f in enumerate(flags))
        tally = "+".join(f"CAST(changed{n} AS INTEGER)" for n in range(len(flags)))
        # Count every edit before limiting the display. Each of the first 64
        # edits must be among the first 64 affected records in its own block.
        sql = (
            "WITH comparisons AS (SELECT l.ordinal AS a,r.ordinal AS b," + expr + join + "),"
            " counts AS (SELECT *,(" + tally + ") AS edits FROM comparisons)"
            " SELECT *,sum(edits) OVER () FROM counts WHERE edits>0"
            " ORDER BY a NULLS LAST,b NULLS LAST LIMIT 64"
        )
        rows = db.execute(sql, paths).fetchall()
        if rows:
            changed += int(rows[0][-1])
        for row in rows:
            a, b = row[:2]
            if row[2]:
                found.append((a, b, -1))
            found.extend((a, b, start + n) for n, flag in enumerate(row[3:-2]) if flag)
        found.sort(key=lambda row: (row[0] is None, row[0], row[1] is None, row[1], row[2]))
        del found[64:]
    return changed, found


def display_values(db, path, indexed, physical, fields, edits, side):
    # Up to 64 changed cells per side, even if one file has thousands of
    # columns. Select at most one extra code point to detect truncation.
    needed = {}
    for index, item in enumerate(edits):
        if item[2] < 0:
            continue
        field = fields[item[2]]
        needed.setdefault(field, {})[item[side]] = index
    values = {}
    for field, positions in needed.items():
        expr = physical[field]
        if sql_type(indexed[field]) == "VARCHAR":
            expr = f"substr({expr},1,257)"
        params = ",".join("?" for _ in positions)
        sql = f"SELECT ordinal,{expr} FROM read_parquet(?) WHERE ordinal IN ({params})"
        for ordinal, value in db.execute(sql, [path, *positions]).fetchall():
            values[positions[ordinal]] = display_value(value)
    return values


def compare(q, db, source, right):
    schema_check(q["right"], q["limits"], stored=True)
    cols = q["schema"]["columns"]
    other = q["right"]["columns"]
    left = {c["id"]: f for c, f in zip(cols, sql_cols(cols))}
    rhs = {c["id"]: f for c, f in zip(other, sql_cols(other))}
    a = {c["id"]: c for c in cols}
    b = {c["id"]: c for c in other}
    shared, skipped = [], []
    for k in left:
        if k not in rhs:
            continue
        reason = incompatible(a[k], b[k])
        if reason:
            skipped.append(dict(column=k, reason=reason))
        else:
            shared.append(k)
    keys, alignment = record_match(db, q["recipe"], shared, [(left, a, source), (rhs, b, right)])
    changed, positions = changed_positions(db, [source, right], left, rhs, keys, shared)
    before = display_values(db, source, a, left, shared, positions, 0)
    after = display_values(db, right, b, rhs, shared, positions, 1)
    edits = []
    for index, (first, second, n) in enumerate(positions):
        edit = dict(record=first, otherRecord=second)
        if n < 0:
            kind = "added" if first is None else "removed" if second is None else "moved"
            edit.update(column="ordinal", operation=kind, before=first, after=second)
        else:
            edit["column"] = shared[n]
            for side, value in [("before", before[index]), ("after", after[index])]:
                if isinstance(value, str) and len(value) > 256:
                    edit[side + "Clipped"] = True
                    value = value[:256]
                edit[side] = value
        edits.append(edit)
    return {
        "result": {
            "counts": {"total": 0, "selected": 0, "used": 0},
            "hashes": {"used": digest([])},
            "estimates": dict(
                edits=edits,
                key=keys[0] if keys else None,
                alignment=alignment,
                **({"visit": keys[1]} if len(keys) == 2 else {}),
                skipped=skipped,
                changed=changed,
                truncated=changed > len(edits),
            ),
        }
    }
