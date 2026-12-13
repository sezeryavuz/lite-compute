# SPDX-License-Identifier: Apache-2.0
"""Map derived observations back to the ordered inputs of one recipe."""

import hashlib
import json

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


def members(db, source, keys):
    # One streaming pass over the grouping keys with the same ordinal order
    # as the source version. The digest commits to each input ordinal plus LF.
    sql = "SELECT " + ",".join(keys + ["ordinal"]) + " FROM read_parquet(?) ORDER BY ordinal"
    cur = db.execute(sql, [source])
    hashes = {}
    size = 0
    while batch := cur.fetchmany(256):
        for row in batch:
            key = row[:-1]
            h = hashes.get(key)
            if h is None:
                size += sum(len(str(k).encode()) for k in key)
                need(
                    len(hashes) < 10000 and size <= 8 * MIB,
                    "GROUP_LIMIT",
                    "Use fewer or shorter group keys.",
                )
                h = hashes[key] = hashlib.sha256()
            h.update((str(row[-1]) + "\n").encode("ascii"))
    return hashes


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
