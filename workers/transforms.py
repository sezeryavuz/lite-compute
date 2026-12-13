# SPDX-License-Identifier: Apache-2.0
import json
import os
from copy import deepcopy
from decimal import Inexact, localcontext

from common import Reject, digest, fields, need, unit
from data_worker import materialize, sql_cols, string
from expressions import compile_tree, convert_unit
from provenance import combine, members
from readers import NUMBERS, schema_check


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
            "version": "1.0.1",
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
    select = "ordinal," + ",".join(names.values()) + (",ancestry" if carried else "")
    end = -1 if carried else None

    def link(row):
        return json.loads(row[-1]) if carried else [row[0]]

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
            c.update({k: v for k, v in step.items() if k not in ("op", "column", "floatReview")})
            edit = lambda r: r[key]
        elif op == "recode":
            fields(step, ["op", "column", "mapping"], ["levels", "reference"])
            need(c["type"] in ("text", "category", "ordered", "id") and isinstance(step["mapping"], dict))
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

            def edit(r):
                before = r[step["unitColumn"]] if "unitColumn" in step else previous
                value = convert_unit(r[key], before, step["to"])
                if "unitColumn" in step:
                    r[step["unitColumn"]] = step["to"]
                return value
    elif op in ("filter", "derive"):
        fields(
            step, ["op", "expr"] + (["id", "name"] if op == "derive" else []), ["floatReview", "scale"]
        )
        t, u, edit, cost = compile_tree(step["expr"], cols, step.get("floatReview", False))
        if op == "derive":
            key = step["id"]
            need(key not in cols)
            new[key] = dict(id=key, name=step["name"], type=t, unit=u, scale=step.get("scale", 0))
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
                and cols[k].get("scale") == other[v].get("scale"),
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
        for k, c in other.items():
            if k in keys.values():
                continue
            target = step["prefix"] + k
            need(target not in new)
            new[target] = dict(c, id=target, name=step["prefix"] + c["name"])
            fields_sql.append("r." + rnames[k])
        sql = (
            "SELECT l.ordinal,r.ordinal,"
            + ",".join(fields_sql)
            + (",l.ancestry" if carried else "")
            + join
        )
        if step["how"] == "inner":
            sql += " WHERE r.ordinal IS NOT NULL"
        sql += " ORDER BY l.ordinal"
        cur = db.execute(sql, params)

        def joined():
            for row in read(cur):
                origin = link(row)
                if row[1] is not None:
                    origin = combine([origin, {"right": [row[1]]}])
                yield row[2:end], origin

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
            projections.append(funcs[fn] + "(" + names[k] + ")")
            new[j] = dict(
                id=j,
                name=j,
                type="int64" if fn == "count" else "float64",
                unit="1" if fn == "count" else unit(cols[k]) + ("^2" if fn == "variance" else ""),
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
        new[step["value"]] = dict(first, id=step["value"], name=step["value"])

        def unpivot():
            for row in read(db.execute(sql, params)):
                r = dict(zip(cols, row[1:end], strict=True))
                for k in stack:
                    yield [*(r[j] for j in keep), k, r[k]], link(row)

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
        projections = keys + ["first(" + val + ") FILTER (" + var + "=?)" for _ in levels]
        sql = (
            "SELECT "
            + ",".join(
                projections
                + [("list(ancestry ORDER BY ordinal)" if carried else "list(ordinal ORDER BY ordinal)")]
            )
            + " FROM "
            + base
            + " GROUP BY "
            + ",".join(keys)
            + " ORDER BY min(ordinal)"
        )
        cur = db.execute(sql, [*levels, source])

        def pivoted():
            for r in read(cur):
                yield r[:-1], combine([json.loads(v) for v in r[-1]]) if carried else r[-1]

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
