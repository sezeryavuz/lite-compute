# SPDX-License-Identifier: Apache-2.0
"""Stream group membership and moments. Admit order statistics separately."""

import hashlib
from collections import Counter

from common import MIB, digest, fields, need, real, unit
from data_worker import string
from precision import projected
from readers import NUMBERS, censored
from reductions import Moments
from units import ABSOLUTE, difference, power_unit

COUNT = {"count", "missing"}
STREAM = {"min", "max", "mean", "sum", "variance", "sd"}
ORDER = {"median", "mad", "iqr", "quantile"}
BASE = " FROM read_parquet(?)"


def specifications(step, cols, new):
    seen = set(new)
    for a in step["aggregates"]:
        fields(a, ["id", "fn", "column"], ["ddof", "probability"])
        key, fn, out = a["column"], a["fn"], a["id"]
        need(key in cols and fn in COUNT | STREAM | ORDER and out not in seen, "AGGREGATE")
        seen.add(out)
        ddof = a.get("ddof", 1)
        p = a.get("probability")
        need(
            ("ddof" not in a or fn in ("variance", "sd") and type(ddof) is int and ddof in (0, 1))
            and (
                (fn == "quantile" and type(p) in (int, float) and 0 <= p <= 1)
                or (fn != "quantile" and "probability" not in a)
            ),
            "AGGREGATE",
            "Choose a probability in [0,1] for quantiles and divisor adjustment 0 or 1 for variance and SD.",
        )
        u = unit(cols[key])
        if fn in COUNT:
            u = "1"
        else:
            need(not censored(cols[key]), "CENSORED", "Aggregation would conceal censored measurements.")
            need(cols[key]["type"] in NUMBERS and u != "mixed", "UNIT")
            need(step.get("floatReview") is True, "FLOAT_REVIEW")
            if fn == "sum":
                need(u not in ABSOLUTE, "ABSOLUTE_TEMPERATURE")
            if fn in ("sd", "variance", "mad", "iqr"):
                u = difference(u)
            if fn == "variance":
                u = power_unit(u, 2)
        new[out] = dict(id=out, name=out, type="int64" if fn in COUNT else "float64", unit=u)


def measures(db, source, keys, spec, names, cols, policy, limits, audit):
    # Count before allocating vectors or constructing a high-cardinality
    # intermediate. A measure may be used in several output columns.
    used = list(dict.fromkeys(a["column"] for a in spec))
    numeric = list(dict.fromkeys(a["column"] for a in spec if a["fn"] not in COUNT))
    complete = ["count(" + names[k] + ")" for k in used]
    counts = db.execute("SELECT " + ",".join(complete) + BASE, [source]).fetchone()
    by_column = dict(zip(used, counts, strict=True))
    audit["missingByMeasure"] = {k: audit["before"] - n for k, n in by_column.items()}
    if policy == "stop":
        for k in numeric:
            if audit["missingByMeasure"][k]:
                ids = db.execute(
                    "SELECT ordinal" + BASE + " WHERE " + names[k] + " IS NULL ORDER BY ordinal LIMIT 64",
                    [source],
                ).fetchall()
                need(
                    False,
                    "MISSING_REQUIRED",
                    "Choose available measures deliberately.",
                    column=k,
                    records=[r[0] for r in ids],
                )
    dense = 0
    for a in spec:
        if a["fn"] in ORDER:
            count = by_column[a["column"]]
            dense += count
            need(
                count <= limits["v"] and dense <= limits["cells"],
                "VECTOR_LIMIT",
                "Reduce the selected rows or use streaming moments.",
            )
    audit["orderedCells"] = dense
    projected(db, BASE + " WHERE TRUE", [source], cols, names, numeric)
    return used


class Group:
    __slots__ = ("first", "n", "members", "present", "moments", "ordered")

    def __init__(self, ordinal, width):
        self.first = ordinal
        self.n = 0
        self.members = hashlib.sha256()
        self.present = [0] * width
        self.moments = {}
        self.ordered = {}


def collect(db, source, keys, used, spec, names):
    streams = {a["column"] for a in spec if a["fn"] in STREAM}
    active = {i for i, k in enumerate(used) if k in streams}
    # Project a flag for counted text to avoid retaining the text itself.
    projection = [names[k] if k in streams else "(" + names[k] + " IS NOT NULL)" for k in used]
    sql = "SELECT " + ",".join(["ordinal", *keys, *projection]) + BASE + " ORDER BY ordinal"
    cur = db.execute(sql, [source])
    groups = {}
    size = 0
    missing_keys = 0
    for row in iter(cur.fetchone, None):
        key = row[1 : 1 + len(keys)]
        oid = row[0]
        if None in key:
            missing_keys += 1
        current = groups.get(key)
        if current is None:
            size += sum(len(str(k).encode()) for k in key)
            need(
                len(groups) < 10000 and size <= 8 * MIB, "GROUP_LIMIT", "Use fewer or shorter group keys."
            )
            current = groups[key] = Group(oid, len(used))
        current.n += 1
        current.members.update((str(oid) + "\n").encode("ascii"))
        for i, value in enumerate(row[1 + len(keys) :]):
            if i in active:
                if value is None:
                    continue
                if i not in current.moments:
                    current.moments[i] = Moments()
                current.moments[i].add(value)
            elif not value:
                continue
            current.present[i] += 1
    return groups, missing_keys


def order_statistics(db, source, keys, names, spec, groups):
    outputs = []
    parameters = []
    projections = keys.copy()
    # A close pair of large quartiles can round to the same number. Use
    # exactly representable differences for spreads in each group.
    bounds = {}
    window = " OVER (" + ("PARTITION BY " + ",".join(keys) if keys else "") + ")"
    for a in spec:
        fn = a["fn"]
        if fn not in ORDER:
            continue
        field = names[a["column"]]
        # Decimal input to a fixed-scale median can lose a fractional
        # place. Use the reviewed projection for every order statistic.
        x = "CAST(CAST(" + field + " AS VARCHAR) AS DOUBLE)"
        if fn in ("iqr", "mad"):
            if field not in bounds:
                index = str(len(bounds))
                bounds[field] = (x, "lo" + index, "hi" + index)
            _, lo, hi = bounds[field]
            x = (
                "("
                + x
                + " - CASE WHEN "
                + lo
                + ">0 AND "
                + hi
                + "-"
                + lo
                + "<="
                + lo
                + "/8 THEN "
                + lo
                + " WHEN "
                + hi
                + "<0 AND "
                + hi
                + "-"
                + lo
                + "<=-"
                + hi
                + "/8 THEN "
                + hi
                + " ELSE 0 END)"
            )
        if fn == "quantile":
            projections.append("quantile_cont(" + x + ",?)")
            parameters.append(a["probability"])
        elif fn == "iqr":
            projections.append("quantile_cont(" + x + ",[0.25,0.75])")
        else:
            projections.append(("median" if fn == "median" else "mad") + "(" + x + ")")
        outputs.append(a)
    if not outputs:
        return
    relation = BASE
    if bounds:
        extrema = [
            "min(" + x + ")" + window + " AS " + lo + ",max(" + x + ")" + window + " AS " + hi
            for x, lo, hi in bounds.values()
        ]
        relation = " FROM (SELECT *," + ",".join(extrema) + BASE + ")"
    sql = "SELECT " + ",".join(projections) + relation
    if keys:
        sql += " GROUP BY " + ",".join(keys)
    cur = db.execute(sql, [*parameters, source])
    for row in iter(cur.fetchone, None):
        current = groups[row[: len(keys)]]
        for a, value in zip(outputs, row[len(keys) :], strict=True):
            if value is not None:
                if a["fn"] == "iqr":
                    value = value[1] - value[0]
                value = real(value)
            current.ordered[a["id"]] = value


def aggregate(db, source, step, cols, names, limits, audit):
    fields(step, ["op", "keys", "aggregates"], ["floatReview", "missing"])
    spec = step["aggregates"]
    given = step["keys"]
    policy = step.get("missing", "stop")
    need(type(given) is list and len(set(given)) == len(given) <= 4 and all(k in cols for k in given))
    need(type(spec) is list and 1 <= len(spec) <= 32)
    need(policy in ("stop", "available_cases"), "MISSING_POLICY")
    need(all(unit(cols[k]) != "mixed" and not censored(cols[k]) for k in given), "GROUP")
    keys = [names[k] for k in given]
    new = {k: cols[k] for k in given}
    specifications(step, cols, new)
    used = measures(db, source, keys, spec, names, cols, policy, limits, audit)
    groups, missing_keys = collect(db, source, keys, used, spec, names)
    order_statistics(db, source, keys, names, spec, groups)
    undefined = Counter()
    audit.update(
        membership="SHA-256 of ordered step-input ordinals, one base-10 integer and LF per member",
        unitRule="Counts are dimensionless. Location retains the source unit. Spread uses differences and variance uses their square.",
        order="First source record per key. Missing keys kept in their own groups.",
        missingKeys=missing_keys,
        undefinedGroups=undefined,
        convention="Binary64 inputs, exact integer accumulators, linear quantiles (type 7), raw MAD. IQR and MAD use exact endpoint shifts for narrow ranges. Sample SD and variance unless ddof is 0.",
    )
    positions = {k: i for i, k in enumerate(used)}

    def reduced():
        for key, g in groups.items():
            values = list(key)
            for a in spec:
                fn = a["fn"]
                i = positions[a["column"]]
                if fn in COUNT:
                    value = g.present[i] if fn == "count" else g.n - g.present[i]
                elif fn in STREAM:
                    value = g.moments[i].get(fn, a.get("ddof", 1)) if i in g.moments else None
                else:
                    value = g.ordered[a["id"]]
                if value is None:
                    undefined[a["id"]] += 1
                values.append(value)
            yield (
                values,
                {
                    "groups": [
                        dict(
                            step=audit["step"],
                            first=g.first,
                            count=g.n,
                            keyDigest=digest([string(x) for x in key]),
                            membership=g.members.hexdigest(),
                        )
                    ]
                },
            )

    return reduced(), list(new.values()), len(new)
