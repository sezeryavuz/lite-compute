# SPDX-License-Identifier: Apache-2.0
"""One ordered mask per analysis. Only reviewed projected columns reach numerical code."""

import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal

from common import canonical, fields, identifier, need, unit, unknown_unit
from data_worker import sql_cols, string
from options import (
    ASSOCIATIONS,
    COMPARISONS,
    INFERENCE,
    MODELS,
    PAIRED,
    PARAMS,
    check_input,
    current_version,
    method_options,
    model_terms,
)
from precision import projected
from readers import NUMBERS, censored, convert
from row_io import BUFFER, line
from tallies import Frequencies, Profile, level_text
from units import multiplicative


def columns(r, k, cols):
    method_options(r, k, cols)
    key = r.get("design", {}).get("unitKey")
    ids = []
    if k in ASSOCIATIONS | {"profile", "holm", "bh"}:
        requested = r.get("columns")
        need(
            type(requested) is list
            and requested
            and all(identifier(v) for v in requested)
            and len(set(requested)) == len(requested),
            "COLUMNS",
        )
        ids = requested.copy()
        if k in {"holm", "bh"}:
            need(len(ids) == 1, "FAMILY")
            if "marginal" in r:
                ids.extend([r["marginal"]["lower"], r["marginal"]["upper"]])
        if r.get("inference"):
            need(len(ids) == 2, "FAMILY", "Request inference for one prespecified pair.")
        if k in ASSOCIATIONS:
            need(2 <= len(ids) <= 16, "WIDTH")
    elif k in ("dot", "norm"):
        ids = [r["x"]] + ([r["y"]] if k == "dot" else [])
    else:
        ids = [r["response"]]
    if k in MODELS:
        predictors = r.get("predictors")
        need(
            isinstance(predictors, list)
            and 1 <= len(predictors) <= 31
            and all(identifier(p) and p in cols for p in predictors)
            and len(set(predictors)) == len(predictors)
            and r["response"] not in predictors,
            "WIDTH",
        )
        model_terms(r, cols)
        ids += predictors
    group = r.get("group")
    if k in COMPARISONS - {"one"} or k in ("chi_square", "fisher"):
        need(group and group not in ids, "GROUP")
    if k in {"welch", "student", "paired", "yuen", "mann_whitney", "signed_rank", "fisher"}:
        need(
            isinstance(r.get("contrast"), list)
            and len(r["contrast"]) == 2
            and all(type(level) is str and level.strip() for level in r["contrast"])
            and len(set(r["contrast"])) == 2,
            "DIRECTION",
        )
    need(all(i in cols for i in ids), "COLUMNS")
    if k not in ("profile", "frequency", "wilson", "chi_square", "fisher"):
        for i in ids:
            c = cols[i]
            if k in ("spearman", "mann_whitney", "kruskal") and c["type"] == "ordered":
                continue
            if k in MODELS and i in r.get("references", {}):
                need(
                    c["type"] in ("category", "ordered") and r["references"][i] in c["levels"],
                    "REFERENCE",
                )
            else:
                need(
                    c["type"] in NUMBERS and unit(c) != "mixed",
                    "UNIT",
                    "Convert mixed units before analysing.",
                )
    if k in ("dot", "norm"):
        multiplicative(*(unit(cols[i]) for i in ids))
    if group:
        need(
            group in cols and unit(cols[group]) != "mixed" and (k == "profile" or group not in ids),
            "GROUP",
        )
        ids.append(group)
    # Never silently transfer an explicit event or contrast from the old
    # negative-zero subgroup to a potentially larger population.
    for column, labels in ((group, r.get("contrast", [])), (r.get("response"), [r.get("event")])):
        if column and cols[column]["type"] == "float64":
            need(
                not any(label in ("0", "-0", "+0", "-0.0", "+0.0") for label in labels),
                "NUMERIC_LEVEL",
                "Both signs of numeric zero use the level 0.0. Review the levels or import literal labels as text.",
                column=column,
            )
    if k in INFERENCE or r.get("inference"):
        need(
            key not in ids,
            "UNIT_KEY",
            "Use a unit key separate from the response, group and model terms.",
        )
    if key and key not in ids and (k in INFERENCE or k == "profile" or r.get("inference")):
        ids.append(key)
    need(
        k in ("profile", "frequency") or not any(censored(cols[i]) for i in ids),
        "CENSORED",
        "Use a design that accounts for censored measurements.",
    )
    return list(dict.fromkeys(ids))


def predicates(items, cols, names):
    need(isinstance(items, list) and len(items) <= 32)
    sql = []
    args = []
    for f in items:
        fields(f, ["column", "op"], ["bounds", "value", "unit"])
        i, op = f["column"], f["op"]
        need(identifier(i) and i in cols, "COLUMNS")
        name = names[i]
        if op in ("isNull", "notNull"):
            fields(f, ["column", "op"])
            sql.append(name + (" IS NULL" if op == "isNull" else " IS NOT NULL"))
            continue
        c = cols[i]
        need(unit(c) == f.get("unit", "") != "mixed", "FILTER_UNIT", "Use the declared unit.")
        fields(f, ["column", "op", "bounds" if op == "between" else "value"], ["unit"])
        need(op in ("eq", "ne", "lt", "le", "gt", "ge", "between"), "FILTER")
        ordered = c["type"] == "ordered" and op not in ("eq", "ne")
        need(
            c["type"] != "category" or op in ("eq", "ne"),
            "LEVELS",
            "Use an ordered dictionary for inequalities.",
        )
        if ordered:
            name = "list_position(?, " + name + ")"
            args.append(c["levels"])

        def value(x):
            need(isinstance(x, str), "FILTER")
            parsed = convert(x, c)
            return c["levels"].index(parsed) + 1 if ordered else parsed

        if op == "between":
            need(type(f["bounds"]) is list and len(f["bounds"]) == 2)
            lo, hi = [value(v) for v in f["bounds"]]
            need(
                (Decimal(str(lo)) <= Decimal(str(hi))) if c["type"] in NUMBERS else lo <= hi,
                "FILTER_BOUNDS",
            )
            sql.append(name + " BETWEEN ? AND ?")
            args.extend([lo, hi])
        else:
            symbol = {"eq": "=", "ne": "!=", "lt": "<", "le": "<=", "gt": ">", "ge": ">="}[op]
            sql.append(name + symbol + "?")
            args.append(value(f["value"]))
    return (" AND ".join(sql) or "TRUE"), args


def project(q, db, source):
    r = q["recipe"]
    key = r["method"]
    k, version = key.split("@")
    need(
        k in PARAMS and version == current_version(k),
        "METHOD",
        "Select an installed method version.",
    )
    need(
        k not in ("tukey", "games_howell"),
        "REFERENCE_HOLD",
        "The post-hoc reference comparison is unresolved.",
    )
    cols = {c["id"]: c for c in q["schema"]["columns"]}
    names = dict(zip(cols, sql_cols(cols)))
    ids = columns(r, k, cols)
    # Only an actual inference key is appended as a non-measure. Declaring
    # a selected measure as a descriptive key cannot exempt it from review.
    independent = k in INFERENCE or r.get("inference")
    d = r.get("design", {})
    unitkey = d.get("unitKey") if independent else None
    group = r.get("group")
    numeric = [i for i in ids if cols[i]["type"] in NUMBERS and i != group and i != unitkey]
    limits = q["limits"]
    cond, args = predicates(r.get("where", []), cols, names)
    table = " FROM read_parquet(?)"
    selection = table + " WHERE " + cond
    n = db.execute("SELECT count(*)" + table, [source]).fetchone()[0]
    params = [source, *args]
    if k in ("holm", "bh"):
        need(
            n == len(r["hypotheses"]) and unit(cols[ids[0]]) == "1",
            "FAMILY",
            "Use one dimensionless raw probability per hypothesis. All rows are required.",
        )
    selected = db.execute("SELECT count(*)" + selection, params).fetchone()[0]
    need(selected > 0, "EMPTY", "The selection has no observations.")
    missing = r.get("missing", "stop")
    allowed = (
        "available_cases"
        if k in ("moments", "describe", "frequency", "wilson")
        else "complete_pairs"
        if k in PAIRED
        else "complete_cases"
    )
    need(missing == "stop" or k not in ("profile", "holm", "bh") and missing == allowed, "MISSING_POLICY")
    paired = k in PAIRED
    if k in MODELS:
        width = 1 + len(r["predictors"]) + len(r.get("squares", [])) + len(r.get("interactions", []))
        for i in r.get("references", {}):
            need(i in r["predictors"])
            width += len(cols[i]["levels"]) - 2
        need(width <= 32, "DESIGN_WIDTH", "Use at most 32 design columns including the intercept.")
        # Count only eligible rows. Do this before a high-cardinality
        # distinct scan or a dense design allocation.
        if selected > limits["x"] or selected * width > limits["cells"]:
            complete = " AND ".join(names[i] + " IS NOT NULL" for i in ids)
            usable = db.execute("SELECT count(*)" + selection + " AND " + complete, params).fetchone()[0]
            need(
                usable <= limits["x"] and usable * width <= limits["cells"],
                "DESIGN_LIMIT",
                "Reduce design rows or columns.",
            )
    else:
        width = len(numeric) + sum(
            cols[i]["type"] == "ordered" for i in ids if i != group and i != unitkey
        )
    if unitkey and independent:
        ident = names[unitkey]
        match = ident + ("," + names[group] if paired else "")
        unknown = unknown_unit(ident, cols[unitkey])
        duplicate = db.execute(
            "SELECT min(ordinal),max(ordinal),"
            + unknown
            + selection
            + " GROUP BY "
            + match
            + " HAVING count(*)>1 OR "
            + unknown
            + " ORDER BY 1 LIMIT 1",
            params,
        ).fetchone()
        need(
            not duplicate or not duplicate[2],
            "UNIT_KEY",
            "A sampling key is missing or blank. Review the source.",
            column=unitkey,
            records=sorted(set(duplicate[:2])) if duplicate else [],
        )
        need(
            not duplicate,
            "DUPLICATE_VISIT" if paired else "REPEATED_UNIT",
            "Check the sampling key or choose a paired or repeated design.",
            column=unitkey,
            records=duplicate[:2] if duplicate else [],
        )
    if k not in ("profile", "frequency", "chi_square", "fisher", "wilson"):
        need(
            r.get("floatReview") is True,
            "FLOAT_REVIEW",
            "Review conversion to binary64, including decimal rounding.",
        )
        projected(db, selection, params, cols, names, numeric)
    if k in MODELS:
        # The sampling key has already been checked for every selected
        # record, including those with missing measurements. Only the
        # ordinal and model terms belong in the numerical projection.
        need(ids[-1] == unitkey, "UNIT_KEY")
        ids = ids[:-1]
    # Preserve the full selection bitmap through its digest and the reproducible predicate.
    sql = (
        "SELECT ordinal,ancestry,("
        + cond
        + "),"
        + ",".join(names[i] for i in ids)
        + table
        + " ORDER BY ordinal"
    )
    reasons = defaultdict(Counter)
    positions = {index: i for index, i in enumerate(cols, 1) if i in ids}
    cur = db.execute(sql, [*args, source])
    outside = []
    missing_ids = []
    counts = defaultdict(Counter)
    pairs = {}
    selected_hash = hashlib.sha256()
    used_hash = hashlib.sha256()
    used = 0
    labels = set()
    preview = q["action"] == "preview"
    plane = (n + 7) // 8
    members = bytearray(2 * plane) if not preview or paired else None
    tally = None
    if k == "profile":
        tally = Profile(r, cols, ids)
    if k in ("frequency", "wilson", "chi_square", "fisher"):
        tally = Frequencies(k, r, cols, ids)
    label_bytes = 0
    if paired:
        need(selected <= 2 * limits["v"], "VECTOR_LIMIT")
    integer_terms = k in MODELS and all(cols[i]["type"] == "int64" for i in ids)
    remaining = limits["scratch"] // 2
    with open("matrix", "wb", buffering=BUFFER) as out:

        def use(row):
            nonlocal used, remaining
            used += 1
            if k in MODELS:
                need(
                    used <= limits["x"] and used * width <= limits["cells"],
                    "DESIGN_LIMIT",
                    "Reduce design rows or columns.",
                )
            elif k not in ("profile", "frequency", "chi_square", "fisher", "wilson", "moments"):
                need(
                    used <= limits["v"] and used * width <= limits["cells"],
                    "VECTOR_LIMIT",
                    "Use a smaller reviewed subset.",
                )
            if k == "distribution":
                need(used <= 10000, "EVALUATION_LIMIT")
            if k in ("holm", "bh", "distribution"):
                check_input(k, r, row[1], row[0])
                if "marginal" in r:
                    need(
                        Decimal(str(row[2])) <= Decimal(str(row[3])),
                        "INTERVAL",
                        "The lower bound exceeds the upper bound.",
                        column=ids[1],
                        records=[row[0]],
                    )
            if k == "fisher":
                need(used <= 100000, "FISHER_LIMIT")
            used_hash.update(row[0].to_bytes(8, "big"))
            if members is not None:
                index = row[0] - 1
                members[plane + index // 8] |= 1 << (index % 8)
            if not preview and not tally:
                # Count the exact encoded bytes before writing. Asking
                # for the file position per row defeats buffering on some hosts.
                item = line([row[0], *map(str if integer_terms else string, row[1:])])
                need(len(item) <= remaining, "SCRATCH")
                remaining -= len(item)
                out.write(item)

        # Keep variable-width text and ancestry to a single decoded row.
        for row in iter(cur.fetchone, None):
            oid, trace, eligible, *vals = row
            if not eligible:
                if len(outside) < 64:
                    outside.append(oid)
                continue
            selected_hash.update(oid.to_bytes(8, "big"))
            if members is not None:
                index = oid - 1
                members[index // 8] |= 1 << (index % 8)
            incomplete = None in vals
            if incomplete:
                metadata = json.loads(trace)
                if type(metadata) is dict:
                    for cell in metadata.get("missing", []):
                        if cell["column"] in positions:
                            reasons[positions[cell["column"]]][cell["reason"]] += 1
            g = level_text(vals[ids.index(group)]) if group else "all"
            if group and g is not None and g not in labels:
                label_bytes += len(g.encode())
                need(label_bytes <= 1 << 20, "LABEL_SIZE", "Use shorter group labels.")
                labels.add(g)
                need(
                    len(labels)
                    <= (
                        10000
                        if k == "profile"
                        else 100
                        if k in ("frequency", "chi_square")
                        else 10
                        if k in ("tukey", "games_howell")
                        else 20
                    ),
                    "GROUP_LIMIT",
                )
            counts[g]["selected"] += 1
            if paired:
                pk = vals[ids.index(unitkey)]
                need(g in r["contrast"], "VISITS")
                pairs.setdefault(pk, {})[g] = [oid, *vals]
                continue
            if isinstance(tally, Frequencies):
                tally.observe(g, vals)
            if k != "profile" and incomplete:
                if len(missing_ids) < 64:
                    missing_ids.append(oid)
                counts[g]["missing"] += 1
                continue
            counts[g]["used"] += 1
            if tally:
                tally.add(g, vals)
            use([oid, *vals])
        for pk, visits in pairs.items():
            if len(visits) != 2 or any(None in row for row in visits.values()):
                for g, row in visits.items():
                    counts[g]["missing"] += 1
                    if len(missing_ids) < 64:
                        missing_ids.append(row[0])
                continue
            for g in r["contrast"]:
                counts[g]["used"] += 1
                use(visits[g])
    need(
        not missing_ids or missing == allowed,
        "MISSING_REQUIRED",
        "Every hypothesis needs a resolved probability and all requested endpoints."
        if k in ("holm", "bh")
        else "Review missing values and select " + allowed + ".",
        records=missing_ids,
    )
    need(used or k == "frequency", "EMPTY", "No observations remain after exclusions.")
    if k in ("holm", "bh"):
        need(
            len(r["hypotheses"]) == n == used and unit(cols[ids[0]]) == "1",
            "FAMILY",
            "The raw probabilities must cover every declared hypothesis.",
        )
    if k in ASSOCIATIONS:
        need(used >= 2, "INSUFFICIENT", "Two paired observations are required.")
    if k in MODELS:
        need(used > width, "RESIDUAL_DF", "More independent units than design columns are required.")
    if r.get("contrast"):
        need(labels == set(r["contrast"]), "DIRECTION", "Contrast and observed levels differ.")
    if k in COMPARISONS:
        observed = [n["used"] for g, n in counts.items() if g is not None]
        minimum = 10 if k == "yuen" else 5 if k == "kruskal" else 2
        groups = 3 if k == "kruskal" else 1 if k == "one" else 2
        need(
            len(observed) >= groups and min(observed) >= minimum,
            "TRIM_SIZE" if k == "yuen" else "GROUP_SIZE",
            "Too few eligible observations or groups for this comparison.",
        )
    report = None
    if k == "profile":
        report = tally.finish(db, selection, params, names, used, counts)
    elif tally:
        report = tally.finish(r)
    warnings = []
    if missing_ids:
        warnings.append("MISSING_VALUES")
    unknown = counts.pop(None, None)
    if not counts or any(c["used"] < 10 for c in counts.values()):
        warnings.append("SMALL_N")
    if r.get("exploratory"):
        warnings.append("EXPLORATORY")
    if r.get("floatReview"):
        warnings.append("BINARY64")
    if d.get("kind") in ("unknown", "clustered", "weighted", "repeated", "series"):
        warnings.append("OBSERVED_ROWS_ONLY")
    result = dict(
        counts=dict(total=n, selected=selected, used=used),
        hashes=dict(selected=selected_hash.hexdigest(), used=used_hash.hexdigest()),
        exclusions=dict(
            outside=outside,
            missing=missing_ids,
            outsideCount=n - selected,
            missingCount=selected - used,
            byGroup=counts,
            recordLimit=64,
        ),
        warnings=warnings,
        estimates={},
        diagnostics=[],
    )
    if unknown:
        result["exclusions"]["unknownGroup"] = unknown
    if reasons:
        result["exclusions"]["reasons"] = reasons
    if paired:
        ascending = hashlib.sha256()
        for j, word in enumerate(memoryview(members)[plane:]):
            while word:
                bit = word & -word
                ascending.update((8 * j + bit.bit_length()).to_bytes(8, "big"))
                word ^= bit
        result["exclusions"]["pairedSet"] = ascending.hexdigest()
    if not preview:
        with open("membership", "xb") as f:
            f.write(members)
        with open("population.json", "wb") as f:
            f.write(canonical(dict(ids=ids, result=result, report=report)))
    return {"result": result}
