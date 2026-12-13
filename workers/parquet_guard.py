# SPDX-License-Identifier: Apache-2.0
"""Bounded reader for the Compact Thrift envelopes in flat Parquet files.

Only metadata and page lengths are interpreted here. DuckDB decodes scalars
under the independent OS limit after every chunk has passed preflight.
"""

import os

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


def check(path, limits):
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
            valid(5 not in s and s[3] in (0, 1) and s[1] in (0, 1, 2, 4, 5, 6, 7))
            name = s[4].decode()
            valid(name.casefold() not in names and 0 < len(s[4]) <= 256)
            names.append(name.casefold())
            logical = s.get(10, {})
            valid(set(logical) <= {1, 5, 6, 8, 10})
            if 8 in logical:
                valid(logical[8][1] and set(logical[8][2]) <= {1, 2})
            valid(s.get(6) not in (1, 2, 3, 4, 7, 8, 19, 20, 21))
            if s[1] == 7:
                valid(0 < s[2] <= 16 and (5 in logical or s.get(6) == 5))
            physical.append(
                dict(
                    storage=s[1],
                    nullable=s[3] == 1,
                    precision=s.get(8),
                    scale=s.get(7),
                    converted=s.get(6),
                    utc=8 in logical,
                )
            )
        valid(sum(g[3] for g in groups) == rows)
        ceiling = min(100 * length, limits["expanded"])
        total = actual = 0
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
                f.seek(pos)
                counted = 0
                while f.tell() < end:
                    page = Compact(f, min(end, f.tell() + MIB)).value()
                    valid(page[1] in (0, 2, 3))
                    valid(0 <= page[2] <= 16 * MIB and 0 <= page[3] <= min(end - f.tell(), 16 * MIB))
                    actual += page[2]
                    valid(actual <= ceiling)
                    if page[1] == 2:
                        valid(0 <= page[7][1] <= min(rows, 2000000))
                    else:
                        n = page[5 if page[1] == 0 else 8][1]
                        valid(0 < n <= group[3])
                        counted += n
                    f.seek(page[3], 1)
                valid(counted == group[3] and f.tell() == end)
        return dict(rowGroups=len(groups), physical=physical, declaredBytes=total, pageBytes=actual)
