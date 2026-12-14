# SPDX-License-Identifier: Apache-2.0
import json
import os
from copy import deepcopy
from decimal import Inexact, localcontext
from itertools import groupby

from common import MIB, Reject, digest, fields, need, unit
from data_worker import materialize, sql_cols
from expressions import compile_tree, tree
from grouping import aggregate
from precision import operands, projected
from provenance import RecordSet, ancestor, annotations, combine, links
from readers import NUMBERS, censored, schema_check
from units import convert_unit


def read(cur):
    # A single field can occupy one MiB. Keep Python batches bounded
    # even when each observation contains large text or pivot ancestry.
    return iter(cur.fetchone, None)


def apply(q, db, source, right):
    fields(q["recipe"], ["steps"])
    steps = q["recipe"]["steps"]
    need(1 <= len(steps) <= 32, "STEP_LIMIT")
    need(sum(t.get("op") == "join" for t in steps) <= 2, "JOIN_LIMIT")
    need(sum(t.get("op") == "derive" for t in steps) <= 16, "DERIVE_LIMIT")
    need(bool(right) == any(t.get("op") == "join" for t in steps), "JOIN_INPUT")
    schema = deepcopy(q["schema"])
    history = []
    with open("membership", "xb"):
        pass
    work = 0
    for idx, step in enumerate(steps):
        cols = {c["id"]: c for c in schema["columns"]}
        names = dict(zip(cols, sql_cols(cols)))
        n = db.execute("SELECT count(*) FROM read_parquet(?)", [source]).fetchone()[0]
        audit = {
            "step": idx + 1,
            "op": step["op"],
            "before": n,
            "version": "1.2.0",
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
    copied = None
    read_offset = None
    expr = tree(step.get("expr")) if op in ("derive", "filter") else None
    copy_field = op == "derive" and type(expr) is dict and "column" in expr
    to_instant = op == "cast" and step.get("type") == "timestamp"
    if copy_field or to_instant:
        need(step.get("annotationRule") == "field-annotations@1", "ANNOTATION_REVIEW")
        step = step.copy()
        audit.update(version="1.7.0", annotationRule=step.pop("annotationRule"))
    else:
        need("annotationRule" not in step, "ANNOTATION_REVIEW")

    def link(row, transfer=None):
        nonlocal same
        if not carried and row[-1].startswith("["):
            return [row[0]]
        if transfer is None:
            if same is None:
                same = annotations(cols, new, {k: k for k in cols if k in new})
            transfer = same
        prior = json.loads(row[-1])
        origin = transfer(ancestor(row[0], prior, carried), prior)
        # Transfer the source annotations a second time for a direct
        # copy. A computed result does not have one source field.
        return copied(origin, prior) if copied else origin

    sql = "SELECT " + select + " FROM " + base + " ORDER BY ordinal"
    cost = 1
    edit = None
    relabel = None

    def ids(items):
        need(len(items) == len(set(items)) and all(i in names for i in items))
        return [names[i] for i in items]

    if op == "sort":
        fields(step, ["op", "keys"], ["descending"])
        keys = ids(step["keys"])
        need(keys)
        for idx, key in enumerate(step["keys"]):
            if cols[key]["type"] == "ordered":
                keys[idx] = "list_position(?, " + names[key] + ")"
                params.append(cols[key]["levels"])
        audit["order"] = (
            "Listed keys, declared order for ordinal categories, missing last, then input ordinal"
        )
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
            if to_instant and cols[key]["type"] != "timestamp":
                read_offset = key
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
            fields(step, ["op", "column", "to", "scale"], ["unitColumn", "keepUnitLabels"])
            keep = step.get("keepUnitLabels", False)
            need(
                type(keep) is bool and ("keepUnitLabels" not in step or "unitColumn" in step),
                "STEP_OPTION",
                "Only a row-specific conversion has source unit labels.",
            )
            previous = unit(c)
            need(c["type"] in NUMBERS and ("unitColumn" in step) == (previous == "mixed"), "UNIT")
            c.update(type="decimal", unit=step["to"], scale=step["scale"])
            audit["version"] = "1.3.0"
            audit["unitRule"] = previous + " to " + step["to"]
            audit["unitColumn"] = step.get("unitColumn", "")
            audit["conversion"] = {}
            if "unitColumn" in step:
                uc = step["unitColumn"]
                need(uc in cols and cols[uc]["type"] in ("text", "category", "ordered"), "UNIT")
                # The label on a row can describe more than one measure.
                # Overwriting it could rescale the next measure incorrectly.
                need(
                    keep or not any(unit(col) == "mixed" for col in new.values()),
                    "SHARED_UNIT_LABELS",
                    "Keep the source unit labels while another measurement has mixed units.",
                    column=uc,
                )
                audit["unitLabels"] = "source" if keep else "target"
                if not keep:
                    relabel = uc
                    new[uc] = {"id": uc, "name": cols[uc]["name"], "type": "text"}

            def edit(r):
                before = r[step["unitColumn"]] if "unitColumn" in step else previous
                value = convert_unit(r[key], before, step["to"], audit["conversion"])
                if relabel:
                    r[relabel] = step["to"]
                return value
    elif op in ("filter", "derive"):
        fields(
            step, ["op", "expr"] + (["id", "name"] if op == "derive" else []), ["floatReview", "scale"]
        )
        t, u, edit, cost = compile_tree(expr, cols, step.get("floatReview", False))
        if step.get("floatReview"):
            projected(db, " FROM " + base + " WHERE TRUE", params, cols, names, operands(expr))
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
                    "column" in expr,
                    "TYPE",
                    "Use a named source to retain its dictionary or date convention.",
                )
                new[key] = dict(cols[expr["column"]], id=key, name=step["name"])
            if copy_field:
                original = expr["column"]
                for option in ("nulls", "nullReasons"):
                    if option in cols[original]:
                        new[key][option] = cols[original][option]
                copied = annotations(cols, new, {original: key})
            audit["unitRule"] = "Expression result in " + (u or t)
        else:
            need(t == "bool")
    elif op == "join":
        fields(step, ["op", "keys", "cardinality", "how", "prefix"], ["keyRule"])
        keys = step["keys"]
        left = ids(list(keys))
        other = {c["id"]: c for c in q["right"]["columns"]}
        rnames = dict(zip(other, sql_cols(other)))
        rhs = [rnames[k] for k in keys.values()]
        need(len(left) > 0 and len(set(rhs)) == len(left))
        for k, v in keys.items():
            need(
                cols[k]["type"] == other[v]["type"] != "float64"
                and unit(cols[k]) == unit(other[v]) != "mixed"
                and cols[k].get("scale", 0) == other[v].get("scale", 0)
                and cols[k].get("levels") == other[v].get("levels")
                and cols[k].get("reference") == other[v].get("reference"),
                "JOIN_TYPE",
            )
        need(step["cardinality"] in ("1:1", "m:1") and step["how"] in ("left", "inner"))
        # A null key will never match. A blank string is present in the
        # typed table but cannot identify two records as belonging together.
        positions = {k: i for i, k in enumerate(cols, 2)}
        text_keys = [
            (k, positions[k]) for k in keys if cols[k]["type"] in ("id", "text", "ordered", "category")
        ]
        if text_keys or "keyRule" in step:
            need(step.get("keyRule") == "nonblank-exact@1", "JOIN_KEY")
            audit.update(version="1.5.0", keyRule=step["keyRule"])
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
                    "SELECT min(ordinal),max(ordinal) FROM "
                    + base
                    + " WHERE "
                    + where
                    + " GROUP BY "
                    + ",".join(ks)
                    + " HAVING count(*)>1 ORDER BY min(ordinal) LIMIT 1",
                    [path],
                ).fetchone()
                name = "lookup" if side == "right" else "left"
                need(
                    not dup,
                    "DUPLICATE_KEY",
                    "Two records in the " + name + " input share a non-null join key.",
                    records=list(dup) if dup else [],
                )
        join = (
            " FROM "
            + base
            + " l LEFT JOIN "
            + base
            + " r ON "
            + " AND ".join("l." + a + "=r." + b for a, b in zip(left, rhs))
        )
        params = [source, right]
        unmatched = RecordSet(audit["before"])
        nr = db.execute("SELECT count(*) FROM " + base, [right]).fetchone()[0]
        right_unmatched = RecordSet(nr)
        orphaned = (
            "SELECT r.ordinal"
            + join.replace(" l LEFT JOIN ", " l RIGHT JOIN ")
            + " WHERE l.ordinal IS NULL ORDER BY r.ordinal"
        )
        for (oid,) in read(db.execute(orphaned, params)):
            right_unmatched.add(oid)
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
        sql += " ORDER BY l.ordinal"
        cur = db.execute(sql, params)

        attach = annotations(other, new, relation)

        def joined():
            for row in read(cur):
                if row[1] is None:
                    unmatched.add(row[0])
                    if step["how"] == "inner":
                        continue
                origin = links(link(row))
                if row[1] is not None:
                    for field, index in text_keys:
                        need(
                            row[index].strip(),
                            "JOIN_KEY",
                            "A blank value cannot identify a match. Review the left key or declare a missing token.",
                            column=field,
                            records=[row[0]],
                        )
                    origin["right"] = sorted(set(origin.get("right", [])) | {row[1]})
                    origin = attach(origin, json.loads(row[-2]))
                elif relation:
                    for i in range(len(cols) + 1, len(new) + 1):
                        origin.setdefault("missing", []).append(
                            dict(column=i, kind="absent", reason="structural")
                        )
                yield row[2:-2], origin
            unmatched.finish(audit, "unmatched", excluded=step["how"] == "inner")
            right_unmatched.finish(audit, "rightUnmatched")

        return joined(), list(new.values()), len(fields_sql)
    elif op == "group":
        return aggregate(db, source, step, cols, names, q["limits"], audit)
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
        fields(step, ["op", "keys", "variable", "value", "levels", "keyRule"])
        keys = ids(step["keys"])
        need(step["keyRule"] == "complete-exact@2", "PIVOT_KEY")
        for key in step["keys"]:
            c = cols[key]
            need(
                unit(c) != "mixed" and not censored(c) and c["type"] != "float64",
                "PIVOT_KEY",
                "Choose an exact key in one unit without censoring. Convert mixed readings first.",
                column=key,
            )
        audit.update(
            version="1.5.0",
            keyRule=step["keyRule"],
            unitRule="Complete exact keys with one declared unit per field",
        )
        var = names[step["variable"]]
        val = names[step["value"]]
        levels = step["levels"]
        need(keys and 0 < len(levels) <= 128 and len(set(levels)) == len(levels), "PIVOT_LIMIT")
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
        # A filtered aggregate for every label allocates a large matrix
        # of states even for one group. Assign each group its earliest
        # ordinal and assemble a single row at a time in the chosen order.
        sql = (
            "SELECT min(ordinal) OVER (PARTITION BY "
            + ",".join(keys)
            + ") AS first_id,"
            + ",".join([*keys, "ordinal", "ancestry", var, val])
            + " FROM "
            + base
            + " ORDER BY first_id,ordinal"
        )
        cur = db.execute(sql, [source])
        keymeta = annotations(cols, new, {k: k for k in step["keys"]})
        transfers = {k: annotations(cols, new, {step["value"]: k}) for k in levels}

        def pivoted():
            seen = set()
            for _, group in groupby(read(cur), key=lambda r: r[0]):
                cells = {}
                positions = {}
                trace = {}
                origin = {}
                weight = 0
                for r in group:
                    ordinal, lineage, label, value = r[-4:]
                    need(label in transfers, "PIVOT_LEVELS")
                    for field, component in zip(step["keys"], r[1:-4], strict=True):
                        need(
                            component is not None
                            and (not isinstance(component, str) or component.strip()),
                            "PIVOT_KEY",
                            "A missing or blank key cannot identify a record. Correct it or explicitly filter this row before spreading.",
                            column=field,
                            records=[ordinal],
                        )
                    if label in cells:
                        raise Reject(
                            "DUPLICATE_PIVOT",
                            "Two rows have the same key and output label.",
                            step["variable"],
                            [positions[label], ordinal],
                        )
                    positions[label] = ordinal
                    if isinstance(value, str):
                        weight += len(value.encode("utf-8"))
                        need(weight <= 8 * MIB, "RECORD_SIZE")
                    prior = json.loads(lineage)
                    if not cells:
                        identity = r[1:-4]
                        trace = keymeta({}, prior)
                    origin = combine([origin, ancestor(ordinal, prior, carried)])
                    trace = transfers[label](trace, prior)
                    cells[label] = value
                    seen.add(label)
                for i, level in enumerate(levels, len(keys) + 1):
                    if level not in cells:
                        trace.setdefault("missing", []).append(
                            dict(column=i, kind="absent", reason="structural")
                        )
                origin.update(trace)
                yield [*identity, *(cells.get(k) for k in levels)], origin
            need(len(seen) == len(levels), "PIVOT_LEVELS")

        return pivoted(), list(new.values()), len(levels)
    else:
        raise Reject("TRANSFORM", "Use a supported typed operation.")

    def mapped():
        if op == "sort":
            moved = RecordSet(audit["before"])
            for position, row in enumerate(read(db.execute(sql, params)), 1):
                if row[0] != position:
                    moved.add(row[0])
                yield row[1:end], link(row)
            moved.finish(audit, "moved")
            audit["changedCount"] = 0
            return
        changed = RecordSet(audit["before"]) if edit else None
        for row in read(db.execute(sql, params)):
            r = dict(zip(old, row[1:end], strict=True))
            if edit:
                try:
                    with localcontext() as ctx:
                        ctx.prec = 90
                        ctx.traps[Inexact] = True
                        old_label = r[relabel] if relabel else None
                        value = edit(r)
                    if op == "filter":
                        if value is not True:
                            changed.add(row[0])
                            continue
                    else:
                        retyped = op == "cast" and value is not None and cols[key] != new[key]
                        label_changed = relabel and r[relabel] != old_label
                        if retyped or label_changed or r.get(key) != value or op == "derive":
                            changed.add(row[0])
                        r[key] = value
                except (ArithmeticError, ValueError, TypeError, Reject) as exc:
                    raise Reject(
                        "DOMAIN",
                        "Check dimensions, range, conversion and zero denominators.",
                        records=[row[0]],
                    ) from exc
            origin = link(row)
            if read_offset and isinstance(r[read_offset], str):
                # Only the input spelling has this offset. The materializer
                # validates the entire timestamp before storing a UTC value.
                stamp = r[read_offset]
                origin = links(origin)
                origin.setdefault("offsets", {})[read_offset] = "Z" if stamp.endswith("Z") else stamp[-6:]
            yield [r[k] for k in new], origin
        if changed is not None:
            changed.finish(audit, "excluded" if op == "filter" else "changed", excluded=op == "filter")
        else:
            audit["changedCount"] = 0

    return mapped(), list(new.values()), cost
