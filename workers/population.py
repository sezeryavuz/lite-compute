# SPDX-License-Identifier: Apache-2.0
"""One ordered mask per analysis. Only reviewed projected columns reach numerical code."""

import hashlib
import json
from collections import Counter, defaultdict
from decimal import Decimal

from common import canonical, fields, need, unit
from data_worker import sql_cols, string
from precision import projected
from readers import NUMBERS, censored, convert
from tallies import Frequencies, Profile, level_text
from units import multiplicative

COMPARISONS = {
    "welch",
    "student",
    "paired",
    "one",
    "yuen",
    "mann_whitney",
    "signed_rank",
    "kruskal",
    "anova",
    "welch_anova",
    "tukey",
    "games_howell",
}
MODELS = {"linear", "hc3"}
ASSOCIATIONS = {"covariance", "pearson", "spearman"}
INFERENCE = COMPARISONS | MODELS | {"chi_square", "fisher", "wilson"}
PAIRED = {"paired", "signed_rank"}
BASE = {"method", "design", "missing", "where", "floatReview", "family", "exploratory"}
TAILS = {"alternative", "confidence"}
PARAMS = {
    "profile": {"columns", "group"},
    "frequency": {"response", "group"},
    "wilson": {"response", "event", "confidence"},
    "describe": {"response", "group", "ddof", "quantiles"},
    "moments": {"response", "group", "ddof"},
    "dot": {"x", "y"},
    "norm": {"x"},
    "fisher": {"response", "group", "event", "contrast", "fixedMargins", "confidence"},
    "chi_square": {"response", "group"},
}
for k in ASSOCIATIONS:
    PARAMS[k] = {"columns", "inference", "confidence"}
for k in COMPARISONS:
    PARAMS[k] = {
        "response",
        "group",
        "contrast",
        "symmetry",
        "commonVariance",
        "null",
        "nullUnit",
        "precision",
    } | TAILS
for k in MODELS:
    PARAMS[k] = {"response", "predictors", "squares", "interactions", "references", "confidence"}
for k in ("holm", "bh"):
    PARAMS[k] = {"columns", "dependence", "hypotheses"}
PARAMS["distribution"] = {"distribution", "response", "operation", "parameters", "quantileUnit"}


def design(r, k, cols):
    d = r.get("design", {"kind": "unknown"})
    fields(
        d,
        ["kind"],
        [
            "unitKey",
            "allocation",
            "independent",
            "assignment",
            "replicate",
            "block",
            "cluster",
            "weight",
            "censoring",
            "frame",
            "target",
            "dependent",
            "visit",
            "ordered",
            "confounders",
            "bias",
            "influence",
            "extrapolation",
            "bivariateNormal",
        ],
    )
    need(
        d["kind"]
        in (
            "unknown",
            "independent",
            "paired",
            "repeated",
            "clustered",
            "weighted",
            "series",
            "descriptive",
        )
    )
    if d.get("unitKey"):
        need(d["unitKey"] in cols, "UNIT_KEY")
    if d.get("censoring"):
        need(
            k in ("profile", "frequency"), "CENSORED", "A censoring model or reviewed subset is required."
        )
    if k not in INFERENCE and not r.get("inference"):
        return
    need(
        d["kind"] == ("paired" if k in PAIRED else "independent")
        and d.get("independent") is True
        and d.get("allocation")
        and d.get("unitKey")
        and not any(
            d.get(t) for t in ("replicate", "block", "cluster", "weight", "dependent", "ordered")
        ),
        "DESIGN",
        "Confirm independent sampling or assignment units. Dependence requires another design.",
    )
    if k in PAIRED:
        need(
            d.get("visit") == r.get("group") and d.get("visit"),
            "VISITS",
            "Choose two ordered visits and a subject key.",
        )
    else:
        need(not d.get("visit"), "DESIGN", "Do not treat visits as independent units.")
    if k in {"student", "tukey", "anova"}:
        need(
            r.get("commonVariance") is True,
            "VARIANCE",
            "Justify a common variance before using this method.",
        )
    if k == "signed_rank":
        need(
            r.get("symmetry") is True and type(r.get("precision")) is int and 0 <= r["precision"] <= 15,
            "SYMMETRY",
        )
    if k == "fisher":
        need(r.get("fixedMargins") is True, "MARGINS", "Confirm fixed margins and group direction.")
    if k == "pearson" and r.get("inference"):
        need(
            d.get("bivariateNormal") is True,
            "NORMALITY",
            "Confirm bivariate normal sampling for the interval.",
        )


def columns(r, k, cols):
    fields(r, ["method"], BASE | PARAMS[k])
    need(
        r.get("alternative", "two-sided") == "two-sided" and str(r.get("confidence", "0.95")) == "0.95",
        "CONVENTION",
    )
    design(r, k, cols)
    key = r.get("design", {}).get("unitKey")
    ids = []
    if k in ASSOCIATIONS | {"profile", "holm", "bh"}:
        ids = r["columns"].copy()
        need(type(ids) is list and ids and len(set(ids)) == len(ids))
        if k in ASSOCIATIONS:
            need(2 <= len(ids) <= 16, "WIDTH")
    elif k in ("dot", "norm"):
        ids = [r["x"]] + ([r["y"]] if k == "dot" else [])
    else:
        ids = [r["response"]]
    if k in MODELS:
        predictors = r["predictors"]
        need(
            isinstance(predictors, list)
            and 1 <= len(predictors) <= 31
            and len(set(predictors)) == len(predictors)
            and r["response"] not in predictors,
            "WIDTH",
        )
        ids += predictors
    group = r.get("group")
    if k in COMPARISONS - {"one"} or k in ("chi_square", "fisher"):
        need(group and group not in ids, "GROUP")
    if k in {"welch", "student", "paired", "yuen", "mann_whitney", "signed_rank", "fisher"}:
        need(
            isinstance(r.get("contrast"), list)
            and len(r["contrast"]) == 2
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
        need(group in cols and unit(cols[group]) != "mixed", "GROUP")
        ids.append(group)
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
        need(i in cols, "COLUMNS")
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
        version == ("1.0.1" if k in MODELS or k == "distribution" else "1.0.0") and k in PARAMS,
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
    numeric = [
        i
        for i in ids
        if cols[i]["type"] in NUMBERS and i != r.get("group") and i != r.get("design", {}).get("unitKey")
    ]
    limits = q["limits"]
    cond, args = predicates(r.get("where", []), cols, names)
    table = " FROM read_parquet(?)"
    selection = table + " WHERE " + cond
    n = db.execute("SELECT count(*)" + table, [source]).fetchone()[0]
    params = [source, *args]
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
    need(missing in ("stop", allowed), "MISSING_POLICY")
    d = r.get("design", {})
    unitkey = d.get("unitKey")
    paired = k in PAIRED
    independent = k in INFERENCE or r.get("inference")
    group = r.get("group")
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
        duplicate = db.execute(
            "SELECT min(ordinal),max(ordinal)"
            + selection
            + " GROUP BY "
            + match
            + " HAVING count(*)>1 OR "
            + ident
            + " IS NULL ORDER BY 1 LIMIT 1",
            params,
        ).fetchone()
        need(
            not duplicate,
            "DUPLICATE_VISIT" if paired else "REPEATED_UNIT",
            "Check the sampling key or choose a paired or repeated design.",
            column=unitkey,
            records=duplicate or [],
        )
    if k not in ("profile", "frequency", "chi_square", "fisher", "wilson"):
        need(
            r.get("floatReview") is True,
            "FLOAT_REVIEW",
            "Review conversion to binary64, including decimal rounding.",
        )
        projected(db, selection, params, cols, names, numeric)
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
    tally = None
    if k == "profile":
        tally = Profile(r, cols, ids)
    if k in ("frequency", "wilson", "chi_square", "fisher"):
        tally = Frequencies(k, r, cols, ids)
    label_bytes = 0
    if paired:
        need(selected <= 2 * limits["v"], "VECTOR_LIMIT")
    with open("matrix", "wb") as out:

        def use(row):
            nonlocal used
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
            if k == "fisher":
                need(used <= 100000, "FISHER_LIMIT")
            used_hash.update(row[0].to_bytes(8, "big"))
            if not preview and not tally:
                out.write(canonical([row[0], *(string(v) for v in row[1:])]) + b"\n")
                need(out.tell() <= limits["scratch"] // 2, "SCRATCH")

        while chunk := cur.fetchmany(1024):
            for row in chunk:
                oid, trace, eligible, *vals = row
                if not eligible:
                    if len(outside) < 64:
                        outside.append(oid)
                    continue
                selected_hash.update(oid.to_bytes(8, "big"))
                if None in vals:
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
                if k != "profile" and any(v is None for v in vals):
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
        "Review missing values and select " + allowed + ".",
        records=missing_ids,
    )
    need(used or k == "frequency", "EMPTY", "No observations remain after exclusions.")
    if r.get("contrast"):
        need(labels == set(r["contrast"]), "DIRECTION", "Contrast and observed levels differ.")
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
    if not preview:
        with open("population.json", "wb") as f:
            f.write(canonical(dict(ids=ids, result=result, report=report)))
    return {"result": result}
