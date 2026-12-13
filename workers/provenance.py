# SPDX-License-Identifier: Apache-2.0
"""Map derived observations back to the ordered inputs of one recipe."""

import hashlib
import json
from itertools import islice

from common import MIB, canonical, need


def links(raw):
    """Single-input rows use a compact encoding to keep large sorts affordable."""
    return {"left": raw} if type(raw) is list else raw


def combine(parts):
    out = {}
    for name, maximum in (("left", 8192), ("right", 8192)):
        ids = sorted({i for span in parts for i in links(span).get(name, ())})
        need(len(ids) <= maximum, "LINEAGE_LIMIT", "Split the reshape across explicit saved versions.")
        if ids:
            out[name] = ids
    groups = {(g["step"], g["first"]): g for span in parts for g in links(span).get("groups", ())}
    need(len(groups) <= 128, "LINEAGE_LIMIT", "Save a separate version after grouping.")
    if groups:
        out["groups"] = list(groups.values())
    return out


def annotations(cols, output, pairs):
    """Precompute index translations. A column ID can change on joins or reshape."""
    targets = {k: i for i, k in enumerate(output, 1)}
    indices = {i: targets[pairs[k]] for i, k in enumerate(cols, 1) if k in pairs}
    timestamps = {k: j for k, j in pairs.items() if output[j]["type"] == "timestamp"}

    def transfer(origin, prior):
        if type(prior) is not dict:
            return origin
        for cell in prior.get("missing", ()):
            if cell["column"] in indices:
                origin = links(origin)
                origin.setdefault("missing", []).append(dict(cell, column=indices[cell["column"]]))
        for key, offset in prior.get("offsets", {}).items():
            if key in timestamps:
                origin = links(origin)
                origin.setdefault("offsets", {})[timestamps[key]] = offset
        return origin

    return transfer


def ancestor(ordinal, prior, carried):
    if not carried:
        return [ordinal]
    if type(prior) is list:
        return prior
    return {k: prior[k] for k in ("left", "right", "groups") if k in prior}


def page(q, db, source, string):
    w = q["window"]
    n = w["limit"]
    start = w["offset"]
    need(0 <= start < w["total"] and 1 <= n <= 200, "WINDOW")
    # The materialized column order is fixed by the coordinator. Bind the
    # page bounds and only project the requested ordinal range.
    cur = db.execute(
        "SELECT * FROM read_parquet(?) WHERE ordinal>? AND ordinal<=? ORDER BY ordinal",
        [source, start, start + n],
    )
    items = []
    size = 0
    for record in iter(cur.fetchone, None):
        ordinal, span, *raw = record
        need(ordinal == start + len(items) + 1, "LINEAGE")
        item = {"ordinal": ordinal, "values": []}
        if not w["inputs"]:
            raw_span = json.loads(span)
            if type(raw_span) is dict:
                item.update(raw_span)
            else:
                item["span"] = raw_span
        elif w["linked"]:
            item.update(links(json.loads(span)))
        for i, v in enumerate(raw, 1):
            value = string(v) if type(v) is not bool else v
            if type(value) is str and len(value) > 256:
                value = value[:256]
                item.setdefault("clipped", []).append(i)
            item["values"].append(value)
        size += len(canonical(item))
        if size > 2 * MIB:
            need(items, "FIELD_SIZE", "Review the source or use fewer columns.")
            break
        items.append(item)
    return {"records": {"items": items}}


class RecordSet:
    """A single step's ordinal domain, independent of its output order."""

    def __init__(self, rows):
        self.rows = rows
        self.plane = bytearray((rows + 7) // 8)
        self.count = 0

    def add(self, ordinal):
        index = ordinal - 1
        mask = 1 << (index % 8)
        need(0 <= index < self.rows and not self.plane[index // 8] & mask, "LINEAGE")
        self.plane[index // 8] |= mask
        self.count += 1

    def examples(self):
        if self.count:
            for j, x in enumerate(self.plane):
                while x:
                    bit = x & -x
                    yield 8 * j + bit.bit_length()
                    x ^= bit

    def finish(self, audit, kind, excluded=False):
        sample = list(islice(self.examples(), 64))
        with open("membership", "ab") as output:
            offset = output.tell()
            output.write(self.plane)
        audit.setdefault("maps", {})[kind] = dict(
            offset=offset, rows=self.rows, count=self.count, sha256=hashlib.sha256(self.plane).hexdigest()
        )
        audit[kind + "Count"] = self.count
        audit[kind + "Sample"] = sample
        if kind in ("unmatched", "rightUnmatched"):
            audit[kind] = self.count
        if kind in ("changed", "excluded"):
            audit.update(changed=sample, changedCount=self.count)
        if excluded:
            audit.update(excluded=sample, excludedCount=self.count)
