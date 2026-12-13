# SPDX-License-Identifier: Apache-2.0
import json
import os
from copy import deepcopy
from decimal import Inexact, localcontext

from common import Reject, digest, fields, need, unit
from data_worker import materialize, sql_cols, string
from expressions import compile_tree
from precision import operands, projected
from provenance import ancestor, annotations, combine, links, members
from readers import NUMBERS, censored, schema_check
from units import ABSOLUTE, convert_unit, difference, power_unit


def read(cur):
    while batch := cur.fetchmany(512):
        for row in batch:
            yield row


def apply(q, db, source, right):
    fields(q["recipe"], ["steps"])
    steps = q["recipe"]["steps"]
    need(1 <= len(steps) <= 32, "STEP_LIMIT")
    need(sum(t.get("op") == "join" for t in steps) <= 2, "JOIN_LIMIT")
    need(sum(t.get("op") == "derive" for t in steps) <= 16, "DERIVE_LIMIT")
    need(bool(right) == any(t.get("op") == "join" for t in steps), "JOIN_INPUT")
    schema = deepcopy(q["schema"])
    history = []
    work = 0
    for idx, step in enumerate(steps):
        cols = {c["id"]: c for c in schema["columns"]}
        names = dict(zip(cols, sql_cols(cols)))
        n = db.execute("SELECT count(*) FROM read_parquet(?)", [source]).fetchone()[0]
        audit = {
            "step": idx + 1,
            "op": step["op"],
            "before": n,
            "version": "1.1.0",
            "changed": [],
            "unitRule": "Retain declared units",
            "inputSchema": digest(schema),
        }
        for key in ("descending", "floatReview"):
            if key in step:
                need(type(step[key]) is bool, "STEP_OPTION")
        if "scale" in step:
            need(type(step["scale"]) is int and 0 <= step["scale"] <= 38, "PRECISION")
        rows, new, cost = operation(db, source, right, q, step, cols, names, audit)
        work += cost * n
        need(work <= 10**9, "EVALUATION_LIMIT")
        schema = dict(
            format="parquet",
            columns=new,
            floatReview=bool(step.get("floatReview") or schema.get("floatReview")),
        )
        schema_check(schema, q["limits"])
        audit["outputSchema"] = digest(schema)
        if idx == len(steps) - 1:
            return rows, schema, {"history": history + [audit], "evaluations": work}
        table = materialize(q, db, rows, schema, {}, True)["table"]
        audit.update(after=table["rows"], typed=table["typed"])
        history.append(audit)
        if idx:
            os.unlink(source)
        source = os.path.abspath("step%d.parquet" % idx)
        os.replace("table.parquet", source)


def operation(db, source, right, q, step, cols, names, audit):
    op = step["op"]
    old = deepcopy(cols)
    new = deepcopy(cols)
    params = [source]
    base = "read_parquet(?)"
    carried = audit["step"] > 1
    select = "ordinal," + ",".join(names.values()) + ",ancestry"
    end = -1
    same = None

    def link(row, transfer=None):
        nonlocal same
        if not carried and row[-1].startswith("["):
            return [row[0]]
        if transfer is None:
            if same is None:
                same = annotations(cols, new, {k: k for k in cols if k in new})
            transfer = same
        prior = json.loads(row[-1])
        return transfer(ancestor(row[0], prior, carried), prior)

    sql = "SELECT " + select + " FROM " + base + " ORDER BY ordinal"
    cost = 1
    edit = None

    def ids(items):
        need(len(items) == len(set(items)) and all(i in names for i in items))
        return [names[i] for i in items]

    if op == "sort":
        fields(step, ["op", "keys"], ["descending"])
        keys = ids(step["keys"])
        need(keys)
        audit["order"] = "Listed keys, missing last, then input ordinal"
        direction = " DESC NULLS LAST" if step.get("descending") else " ASC NULLS LAST"
        sql = (
            "SELECT "
            + select
            + " FROM "
            + base
            + " ORDER BY "
            + ",".join(f + direction for f in keys)
            + ",ordinal"
        )
    elif op == "project":
        fields(step, ["op", "columns"])
        ids(step["columns"])
        new = {i: cols[i] for i in step["columns"]}
    elif op == "rename":
        fields(step, ["op", "column", "name"])
        new[step["column"]]["name"] = step["name"]
    elif op in ("cast", "recode", "convert"):
        key = step["column"]
        c = new[key]
        if op == "cast":
            fields(
                step,
                ["op", "column", "type"],
                ["scale", "unit", "levels", "reference", "floatReview", "format"],
            )
            need(unit(c) == step.get("unit", unit(c)) or c["type"] not in NUMBERS, "DIMENSION")
            need(
                step["type"] in NUMBERS or c["type"] not in NUMBERS,
                "DIMENSION",
                "Keep units on measured quantities.",
            )
            for option in ("scale", "format", "reference", "levels"):
                c.pop(option, None)
            c.update({k: v for k, v in step.items() if k not in ("op", "column", "floatReview")})
            if step["type"] == "float64" and cols[key]["type"] != "float64":
                need(step.get("floatReview") is True, "FLOAT_REVIEW")
            edit = lambda r: r[key]
        elif op == "recode":
            fields(step, ["op", "column", "mapping"], ["levels", "reference"])
            need(c["type"] in ("text", "category", "ordered", "id") and isinstance(step["mapping"], dict))
            need(
                ("levels" in step) == ("reference" in step)
                and all(isinstance(v, str) for v in step["mapping"].values()),
                "LEVELS",
            )
            if "levels" in step:
                c.update(type="category", levels=step["levels"], reference=step["reference"])
            edit = lambda r: step["mapping"].get(r[key], r[key])
        else:
            fields(step, ["op", "column", "to", "scale"], ["unitColumn"])
            previous = unit(c)
            need(c["type"] in NUMBERS and ("unitColumn" in step) == (previous == "mixed"), "UNIT")
            c.update(type="decimal", unit=step["to"], scale=step["scale"])
            audit["unitRule"] = previous + " to " + step["to"]
            audit["unitColumn"] = step.get("unitColumn", "")
            audit["conversion"] = {}
            if "unitColumn" in step:
                uc = step["unitColumn"]
                need(uc in cols and cols[uc]["type"] in ("text", "category", "ordered"), "UNIT")
                new[uc] = {"id": uc, "name": cols[uc]["name"], "type": "text"}

            def edit(r):
                before = r[step["unitColumn"]] if "unitColumn" in step else previous
                value = convert_unit(r[key], before, step["to"], audit["conversion"])
                if "unitColumn" in step:
                    r[step["unitColumn"]] = step["to"]
                return value
    elif op in ("filter", "derive"):
        fields(
            step, ["op", "expr"] + (["id", "name"] if op == "derive" else []), ["floatReview", "scale"]
        )
        t, u, edit, cost = compile_tree(step["expr"], cols, step.get("floatReview", False))
        if step.get("floatReview"):
            projected(db, " FROM " + base + " WHERE TRUE", params, cols, names, operands(step["expr"]))
        if op == "derive":
            key = step["id"]
            need(key not in cols)
            new[key] = dict(id=key, name=step["name"], type=t)
            if u:
                new[key]["unit"] = u
            if t == "decimal":
                new[key]["scale"] = step.get("scale", 0)
            if t in ("ordered", "category", "date", "timestamp"):
                need(
                    "column" in step["expr"],
                    "TYPE",
                    "Use a named source to retain its dictionary or date convention.",
                )
                new[key] = dict(cols[step["expr"]["column"]], id=key, name=step["name"])
            audit["unitRule"] = "Expression result in " + (u or t)
        else:
            need(t == "bool")
    elif op == "join":
        fields(step, ["op", "keys", "cardinality", "how", "prefix"])
        keys = step["keys"]
        left = ids(list(keys))
        other = {c["id"]: c for c in q["right"]["columns"]}
        rnames = dict(zip(other, sql_cols(other)))
        rhs = [rnames[k] for k in keys.values()]
        need(len(left) > 0 and len(set(rhs)) == len(left))
        for k, v in keys.items():
            need(
                cols[k]["type"] == other[v]["type"]
                and unit(cols[k]) == unit(other[v]) != "mixed"
                and cols[k].get("scale", 0) == other[v].get("scale", 0)
                and cols[k].get("levels") == other[v].get("levels")
                and cols[k].get("reference") == other[v].get("reference"),
                "JOIN_TYPE",
            )
        need(step["cardinality"] in ("1:1", "m:1") and step["how"] in ("left", "inner"))
        for path, ks, unique, side in (
            (source, left, step["cardinality"] == "1:1", "left"),
            (right, rhs, True, "right"),
        ):
            where = " AND ".join(k + " IS NOT NULL" for k in ks)
            audit[side + "NullKeys"] = db.execute(
                "SELECT count(*) FROM " + base + " WHERE NOT (" + where + ")", [path]
            ).fetchone()[0]
            if unique:
                dup = db.execute(
                    "SELECT 1 FROM "
                    + base
                    + " WHERE "
                    + where
                    + " GROUP BY "
                    + ",".join(ks)
                    + " HAVING count(*)>1 LIMIT 1",
                    [path],
                ).fetchone()
                need(not dup, "DUPLICATE_KEY", "Duplicate keys could multiply or ambiguously match rows.")
        join = (
            " FROM "
            + base
            + " l LEFT JOIN "
            + base
            + " r ON "
            + " AND ".join("l." + a + "=r." + b for a, b in zip(left, rhs))
        )
        params = [source, right]
        audit["unmatched"] = db.execute(
            "SELECT count(*)" + join + " WHERE r.ordinal IS NULL", params
        ).fetchone()[0]
        audit["rightUnmatched"] = db.execute(
            "SELECT count(*)"
            + join.replace(" l LEFT JOIN ", " l RIGHT JOIN ")
            + " WHERE l.ordinal IS NULL",
            params,
        ).fetchone()[0]
        audit["unitRule"] = "Identical key types, scales and units"
        fields_sql = ["l." + v for v in names.values()]
        relation = {}
        for k, c in other.items():
            if k in keys.values():
                continue
            target = step["prefix"] + k
            need(target not in new)
            relation[k] = target
            new[target] = dict(c, id=target, name=step["prefix"] + c["name"])
            fields_sql.append("r." + rnames[k])
        sql = "SELECT l.ordinal,r.ordinal," + ",".join(fields_sql) + ",r.ancestry,l.ancestry" + join
        if step["how"] == "inner":
            sql += " WHERE r.ordinal IS NOT NULL"
        sql += " ORDER BY l.ordinal"
        cur = db.execute(sql, params)

        attach = annotations(other, new, relation)

        def joined():
            for row in read(cur):
                origin = links(link(row))
                if row[1] is not None:
                    origin["right"] = sorted(set(origin.get("right", [])) | {row[1]})
                    origin = attach(origin, json.loads(row[-2]))
                elif relation:
                    for i in range(len(cols) + 1, len(new) + 1):
                        origin.setdefault("missing", []).append(
                            dict(column=i, kind="absent", reason="structural")
                        )
                yield row[2:-2], origin

        return joined(), list(new.values()), len(fields_sql)
    elif op == "group":
        fields(step, ["op", "keys", "aggregates"], ["floatReview", "missing"])
        keys = ids(step["keys"])
        need(len(keys) <= 4 and 1 <= len(step["aggregates"]) <= 32)
        new = {k: cols[k] for k in step["keys"]}
        projections = keys.copy()
        funcs = {
            "count": "count",
            "mean": "avg",
            "sum": "sum",
            "min": "min",
            "max": "max",
            "sd": "stddev_samp",
            "variance": "var_samp",
            "median": "median",
        }
        for a in step["aggregates"]:
            fields(a, ["id", "fn", "column"])
            k, fn, j = a["column"], a["fn"], a["id"]
            need(fn in funcs and j not in new)
            if fn != "count":
                need(
                    not censored(cols[k]), "CENSORED", "Aggregation would conceal censored measurements."
                )
                need(
                    cols[k]["type"] in NUMBERS and step.get("floatReview") and unit(cols[k]) != "mixed",
                    "FLOAT_REVIEW",
                )
                if step.get("missing") != "available_cases":
                    need(
                        not db.execute(
                            "SELECT 1 FROM " + base + " WHERE " + names[k] + " IS NULL LIMIT 1", [source]
                        ).fetchone(),
                        "MISSING_REQUIRED",
                    )
            u = unit(cols[k])
            if fn == "sum":
                need(u not in ABSOLUTE, "ABSOLUTE_TEMPERATURE")
            if fn in ("variance", "sd"):
                u = difference(u)
            projections.append(funcs[fn] + "(" + names[k] + ")")
            new[j] = dict(
                id=j,
                name=j,
                type="int64" if fn == "count" else "float64",
                unit="1" if fn == "count" else power_unit(u, 2) if fn == "variance" else u,
            )
        projected(
            db,
            " FROM " + base + " WHERE TRUE",
            params,
            cols,
            names,
            [a["column"] for a in step["aggregates"] if a["fn"] != "count"],
        )
        sql = "SELECT " + ",".join(projections + ["min(ordinal)", "count(*)"]) + " FROM " + base
        if keys:
            sql += " GROUP BY " + ",".join(keys)
        sql += " ORDER BY min(ordinal)"
        audit["membership"] = (
            "SHA-256 of ordered step-input ordinals, one base-10 integer and LF per member"
        )
        audit["unitRule"] = (
            "Count is dimensionless. Variance squares the input unit. Review location and scale separately."
        )
        hashes = members(db, source, keys)
        cur = db.execute(sql, [source])
        return (
            (
                (
                    r[:-2],
                    {
                        "groups": [
                            {
                                "step": audit["step"],
                                "first": r[-2],
                                "count": r[-1],
                                "keyDigest": digest([string(x) for x in r[: len(keys)]]),
                                "membership": hashes[r[: len(keys)]].hexdigest(),
                            }
                        ]
                    },
                )
                for r in read(cur)
            ),
            list(new.values()),
            len(projections),
        )
    elif op == "long":
        fields(step, ["op", "columns", "variable", "value"])
        stack = step["columns"]
        ids(stack)
        need(len(stack) > 0 and len(stack) * audit["before"] <= q["limits"]["rows"], "ROWS")
        new = {k: c for k, c in cols.items() if k not in stack}
        keep = list(new)
        need(
            step["variable"] not in new and step["value"] not in new and step["value"] != step["variable"]
        )
        new[step["variable"]] = dict(id=step["variable"], name=step["variable"], type="text")
        first = cols[stack[0]]
        need(
            all(
                (cols[k]["type"], unit(cols[k]), cols[k].get("scale"))
                == (first["type"], unit(first), first.get("scale"))
                for k in stack
            ),
            "DIMENSION",
        )
        for key in ("levels", "reference", "format", "nullReasons", "nulls"):
            need(
                all(cols[k].get(key) == first.get(key) for k in stack),
                "INTERPRETATION",
                "Stack only columns with the same levels and missing-value definitions.",
            )
        new[step["value"]] = dict(first, id=step["value"], name=step["value"])
        transfers = {k: annotations(cols, new, {**{j: j for j in keep}, k: step["value"]}) for k in stack}

        def unpivot():
            for row in read(db.execute(sql, params)):
                r = dict(zip(cols, row[1:end], strict=True))
                for k in stack:
                    yield [*(r[j] for j in keep), k, r[k]], link(row, transfers[k])

        return unpivot(), list(new.values()), len(stack)
    elif op == "wide":
        fields(step, ["op", "keys", "variable", "value", "levels"])
        keys = ids(step["keys"])
        var = names[step["variable"]]
        val = names[step["value"]]
        levels = step["levels"]
        need(keys and 0 < len(levels) <= 128 and len(set(levels)) == len(levels), "PIVOT_LIMIT")
        need(
            not db.execute(
                "SELECT 1 FROM "
                + base
                + " GROUP BY "
                + ",".join(keys + [var])
                + " HAVING count(*)>1 LIMIT 1",
                [source],
            ).fetchone(),
            "DUPLICATE_PIVOT",
        )
        found = [
            r[0]
            for r in db.execute(
                "SELECT DISTINCT " + var + " FROM " + base + " LIMIT 129", [source]
            ).fetchall()
        ]
        need(set(found) == set(levels), "PIVOT_LEVELS")
        new = {k: cols[k] for k in step["keys"]}
        for k in levels:
            need(k not in new)
            new[k] = dict(cols[step["value"]], name=k, id=k)
        need(
            var != val
            and var not in keys
            and val not in keys
            and cols[step["variable"]]["type"] in ("category", "ordered", "text", "id"),
            "PIVOT_LEVELS",
        )
        projections = keys + ["first(" + val + ") FILTER (" + var + "=?)" for _ in levels]
        sql = (
            "SELECT "
            + ",".join(
                projections
                + [
                    "list(struct_pack(oid := ordinal, trace := ancestry, label := "
                    + var
                    + ") ORDER BY ordinal)"
                ]
            )
            + " FROM "
            + base
            + " GROUP BY "
            + ",".join(keys)
            + " ORDER BY min(ordinal)"
        )
        cur = db.execute(sql, [*levels, source])

        keymeta = annotations(cols, new, {k: k for k in step["keys"]})
        transfers = {k: annotations(cols, new, {step["value"]: k}) for k in levels}

        def pivoted():
            for r in read(cur):
                items = [(i["oid"], json.loads(i["trace"]), i["label"]) for i in r[-1]]
                origin = combine([ancestor(i, meta, carried) for i, meta, _ in items])
                origin = keymeta(origin, items[0][1])
                present = set()
                for _, meta, level in items:
                    origin = transfers[level](origin, meta)
                    present.add(level)
                for i, level in enumerate(levels, len(keys) + 1):
                    if level not in present:
                        origin.setdefault("missing", []).append(
                            dict(column=i, kind="absent", reason="structural")
                        )
                yield r[:-1], origin

        return pivoted(), list(new.values()), len(levels)
    else:
        raise Reject("TRANSFORM", "Use a supported typed operation.")

    def mapped():
        if op == "sort":
            for row in read(db.execute(sql, params)):
                yield row[1:end], link(row)
            audit["changedCount"] = 0
            return
        changed = 0
        for row in read(db.execute(sql, params)):
            r = dict(zip(old, row[1:end], strict=True))
            if edit:
                try:
                    with localcontext() as ctx:
                        ctx.prec = 90
                        ctx.traps[Inexact] = True
                        value = edit(r)
                    if op == "filter":
                        if value is not True:
                            changed += 1
                            if changed <= 64:
                                audit["changed"].append(row[0])
                            continue
                    else:
                        if r.get(key) != value or op == "derive":
                            changed += 1
                            if changed <= 64:
                                audit["changed"].append(row[0])
                        r[key] = value
                except (ArithmeticError, ValueError, TypeError, Reject) as exc:
                    raise Reject(
                        "DOMAIN",
                        "Check dimensions, range, conversion and zero denominators.",
                        records=[row[0]],
                    ) from exc
            yield [r[k] for k in new], link(row)
        audit["changedCount"] = changed
        if op == "filter":
            audit.update(excludedCount=changed, excluded=audit["changed"])

    return mapped(), list(new.values()), cost
