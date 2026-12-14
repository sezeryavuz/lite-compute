# SPDX-License-Identifier: Apache-2.0
"""Bounded reader for the Compact Thrift envelopes in flat Parquet files.

Verify page framing and checksums before DuckDB decodes the scalars.
Charge the expanded values as well as the on-disk page representation.
"""

import os
import zlib

from common import MIB, need


def valid(condition):
    need(condition, "PARQUET_STRUCTURE", "Check page sizes, encoding, metadata and flat scalar types.")


class Compact:
    def __init__(self, stream, end):
        self.f = stream
        self.end = end
        self.nodes = 0

    def take(self, size):
        valid(0 <= size <= MIB and self.f.tell() + size <= self.end)
        b = self.f.read(size)
        valid(len(b) == size)
        return b

    def byte(self):
        return self.take(1)[0]

    def var(self):
        n = 0
        for shift in range(0, 70, 7):
            b = self.byte()
            n |= (b & 127) << shift
            if b < 128:
                return n
        valid(False)

    def integer(self):
        n = self.var()
        return (n >> 1) ^ -(n & 1)

    def value(self, t=12, depth=0):
        self.nodes += 1
        valid(depth <= 16 and self.nodes <= 1000000)
        if t in (1, 2):
            return t == 1
        if t == 3:
            return self.byte()
        if t in (4, 5, 6):
            return self.integer()
        if t == 7:
            return self.take(8)
        if t == 8:
            return self.take(self.var())
        if t in (9, 10):
            h = self.byte()
            count = h >> 4
            if count == 15:
                count = self.var()
            valid(count <= 100000)
            return [self.value(h & 15, depth + 1) for _ in range(count)]
        valid(t == 12)
        obj = {}
        fid = 0
        while True:
            h = self.byte()
            if h == 0:
                return obj
            fid = fid + (h >> 4) if h >= 16 else self.integer()
            valid(0 < fid < 256 and fid not in obj)
            obj[fid] = self.value(h & 15, depth + 1)


def field(spec):
    """Require compatible flat storage, converted type and logical annotation."""
    typ, repetition, name = spec[1], spec[3], spec[4]
    valid(5 not in spec and repetition in (0, 1) and typ in (0, 1, 2, 4, 5, 6, 7))
    valid(0 < len(name) <= 256 and b"\0" not in name)
    logical, converted = spec.get(10, {}), spec.get(6)
    valid(isinstance(logical, dict) and len(logical) <= 1 and set(logical) <= {1, 5, 6, 8, 10})
    valid(converted in (None, 0, 5, 6, 9, 10, *range(11, 19)))
    precision, scale, zone, signed, width = None, None, None, None, None
    if 5 in logical or converted == 5:
        valid(set(logical) <= {5} and converted in (None, 5) and typ in (1, 2, 6, 7))
        decimal = logical.get(5, {})
        precision = decimal.get(2, spec.get(8))
        scale = decimal.get(1, spec.get(7))
        valid(spec.get(8, precision) == precision and spec.get(7, scale) == scale)
        valid(0 < precision <= {1: 9, 2: 18}.get(typ, 38) and 0 <= scale <= precision)
        if typ == 7:
            valid(0 < spec[2] <= 16 and 10**precision <= 1 << (8 * spec[2] - 1))
        kind = "decimal"
    elif 8 in logical or converted in (9, 10):
        valid(typ == 2 and set(logical) <= {8} and converted in (None, 9, 10))
        if 8 in logical:
            valid(logical[8][1] is True and set(logical[8][2]) in ({1}, {2}))
            tick = next(iter(logical[8][2]))
            valid(converted in (None, 8 + tick))
        else:
            tick = converted - 8
        zone = "ms" if tick == 1 else "us"
        kind = "UTC instant"
    elif 1 in logical or converted == 0:
        valid(typ == 6 and set(logical) <= {1} and converted in (None, 0))
        kind = "UTF-8"
    elif 6 in logical or converted == 6:
        valid(typ == 1 and set(logical) <= {6} and converted in (None, 6))
        kind = "date"
    elif typ in (1, 2):
        integer = logical.get(10, {})
        width = integer.get(1, 2 ** (3 + (converted - 11) % 4) if converted is not None else 32 * typ)
        signed = integer.get(2, converted is None or converted >= 15)
        valid(type(signed) is bool and width in ((8, 16, 32) if typ == 1 else (64,)))
        code = (15 if signed else 11) + (8, 16, 32, 64).index(width)
        valid(converted in (None, code) and set(logical) <= {10})
        kind = "integer"
    else:
        valid(not logical and converted is None and typ in (0, 4, 5))
        kind = {0: "boolean", 4: "binary32", 5: "binary64"}[typ]
    return dict(
        storage=typ,
        nullable=repetition == 1,
        precision=precision,
        scale=scale,
        converted=converted,
        utc=zone is not None,
        tick=zone,
        signed=signed,
        bits=width,
        kind=kind,
        fixedBytes=spec[2] if typ == 7 else None,
    )


def check(path, limits):
    try:
        return preflight(path, limits)
    except (
        IndexError,
        KeyError,
        UnicodeError,
        ValueError,
        TypeError,
        AttributeError,
        OverflowError,
        zlib.error,
    ):
        valid(False)


def preflight(path, limits):
    length = os.stat(path).st_size
    with open(path, "rb") as f:
        valid(length >= 12 and f.read(4) == b"PAR1")
        f.seek(-8, 2)
        size = int.from_bytes(f.read(4), "little")
        valid(f.read(4) == b"PAR1" and 0 < size <= min(16 * MIB, length - 12))
        start = length - 8 - size
        f.seek(start)
        footer = Compact(f, start + size).value()
        valid(f.tell() == start + size and 8 not in footer and 9 not in footer)
        schema, rows, groups = footer[2], footer[3], footer[4]
        valid(0 < rows <= limits["rows"] and 0 < len(groups) <= 10000)
        valid(1 < len(schema) <= limits["columns"] + 1 and schema[0][5] == len(schema) - 1)
        names = []
        physical = []
        for s in schema[1:]:
            physical.append(field(s))
            name = s[4].decode().casefold()
            valid(name not in names)
            names.append(name)
        valid(sum(g[3] for g in groups) == rows)
        ceiling = min(100 * length, limits["expanded"])
        total = page_bytes = pages = dictionaries = checksums = 0
        ranges = []
        for group in groups:
            valid(len(group[1]) == len(schema) - 1 and group[3] > 0)
            for i, chunk in enumerate(group[1]):
                valid(1 not in chunk and 8 not in chunk and 9 not in chunk)
                meta = chunk[3]
                valid(meta[3] == [schema[i + 1][4]] and meta[1] == schema[i + 1][1])
                valid(meta[4] in (0, 1, 2, 4, 6, 7) and meta[5] == group[3])
                valid(meta[6] > 0 and meta[7] > 0)
                total += meta[6]
                valid(total <= ceiling)
                pos = meta.get(11, meta[9])
                end = pos + meta[7]
                valid(4 <= pos <= meta[9] < end <= start)
                valid(11 not in meta or pos < meta[9])
                ranges.append((pos, end))
                f.seek(pos)
                counted = unpacked = 0
                while f.tell() < end:
                    offset = f.tell()
                    page = Compact(f, min(end, offset + MIB)).value()
                    pages += 1
                    kind, decoded, encoded = page[1], page[2], page[3]
                    valid(kind in (0, 2, 3) and 0 <= decoded <= 16 * MIB)
                    valid(0 <= encoded <= min(end - f.tell(), 16 * MIB))
                    expected_header = {0: 5, 2: 7, 3: 8}[kind]
                    valid(set(page).intersection({5, 6, 7, 8}) == {expected_header})
                    unpacked += f.tell() - offset + decoded
                    page_bytes += decoded
                    valid(unpacked <= meta[6] and page_bytes <= ceiling)
                    skip = 0
                    compressed = meta[4] != 0
                    if kind == 2:
                        valid(offset == meta.get(11) and 0 <= page[7][1] <= min(group[3], 2000000))
                        valid(page[7][2] in (0, 2))
                        dictionaries += 1
                    else:
                        valid(counted > 0 or offset == meta[9])
                        header = page[5 if kind == 0 else 8]
                        n = header[1]
                        valid(0 < n <= group[3] - counted)
                        if kind == 3:
                            valid(0 <= header[2] <= n and header[3] == n)
                            valid(header[6] == 0 and 0 <= header[5] <= min(decoded, encoded))
                            valid(physical[i]["nullable"] or header[2] == header[5] == 0)
                            valid(type(header.get(7, True)) is bool)
                            skip = header[5]
                            compressed = compressed and header.get(7, True)
                        if header[2 if kind == 0 else 4] in (2, 8):
                            valid(11 in meta)
                        counted += n
                    if not compressed:
                        valid(encoded == decoded)
                    # A page CRC covers the on-disk payload, including uncompressed
                    # level bytes. Bound compressed data before invoking any decoder.
                    if 4 in page or (compressed and meta[4] == 2):
                        data = f.read(encoded)
                        valid(len(data) == encoded)
                        if 4 in page:
                            valid(zlib.crc32(data) == page[4] & 0xFFFFFFFF)
                            checksums += 1
                        if compressed and meta[4] == 2:
                            gzip_payload(memoryview(data)[skip:], decoded - skip)
                        del data
                    else:
                        f.seek(encoded, 1)
                valid(counted == group[3] and f.tell() == end and unpacked == meta[6])
        ranges.sort()
        valid(all(a[1] <= b[0] for a, b in zip(ranges, ranges[1:])))
        return dict(
            rowGroups=len(groups),
            physical=physical,
            declaredBytes=total,
            pageBytes=page_bytes,
            pages=pages,
            dictionaryPages=dictionaries,
            checkedPages=checksums,
            declaredRows=rows,
            expansionLimit=ceiling,
        )


def gzip_payload(raw, expected):
    """Verify a single member without retaining expanded page contents."""
    decoder = zlib.decompressobj(31)
    used = 0
    for start in range(0, len(raw), 32768):
        data = raw[start : start + 32768]
        while data:
            piece = decoder.decompress(data, min(65536, max(1, expected - used)))
            used += len(piece)
            valid(used <= expected and not decoder.unused_data)
            data = decoder.unconsumed_tail
    valid(decoder.eof and used == expected)


def values(db, path, quality, names):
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
    fields = quality["physical"]
    # Charge each value in the expanded logical table, including each reuse
    # of a dictionary entry. Short integers still occupy their storage width.
    sizes = [{0: 1, 1: 4, 2: 8, 4: 4, 5: 8, 6: 0, 7: c["fixedBytes"]}[c["storage"]] for c in fields]
    fixed = sum(sizes)
    strings = [i for i, n in enumerate(sizes) if not n]
    used = count = 0
    for row in iter(cur.fetchone, None):
        count += 1
        valid(count <= quality["declaredRows"])
        n = fixed
        for index in strings:
            v = row[index]
            if v is not None:
                n += len(str(v).encode("utf-8"))
        used += n
        need(
            used <= quality["expansionLimit"],
            "EXPANSION",
            "Expanded Parquet values exceed the byte allowance.",
            records=[count],
        )
        need(n <= 8 * MIB, "RECORD_SIZE", "Reduce the decoded row width.", records=[count])
        yield row
    valid(count == quality["declaredRows"])
    quality["valueBytes"] = used
