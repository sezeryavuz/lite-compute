# SPDX-License-Identifier: Apache-2.0
"""Closed, unit-checked row expressions. No evaluation of source text."""

import math
from decimal import Decimal

from common import fields, need, real, unit
from readers import NUMBER, NUMBERS, censored
from units import add_units, multiplicative, power_unit, product, quotient, root_unit, valid_unit


def test(op, a, b):
    if op == "eq":
        return a == b
    if op == "ne":
        return a != b
    if op == "lt":
        return a < b
    if op == "le":
        return a <= b
    if op == "gt":
        return a > b
    if op == "ge":
        return a >= b
    raise ValueError()


def arity(op):
    if op in ("abs", "sqrt", "log", "exp", "pow", "isNull", "notNull"):
        return 1
    if op == "if":
        return 3
    need(op in ("and", "or", "eq", "ne", "lt", "le", "gt", "ge", "add", "sub", "mul", "div"))
    return 2


def tree(expr):
    if type(expr) is not dict or "prefix" not in expr:
        return expr
    fields(expr, ["prefix"])
    nodes = expr["prefix"]
    need(type(nodes) is list and 1 <= len(nodes) <= 64, "EXPRESSION_LIMIT")
    pos = 0

    def read(depth):
        nonlocal pos
        need(depth <= 8, "EXPRESSION_LIMIT")
        need(pos < len(nodes))
        token = nodes[pos]
        pos += 1
        need(type(token) is dict and "args" not in token)
        if "op" not in token:
            return token
        return dict(token, args=[read(depth + 1) for _ in range(arity(token["op"]))])

    root = read(1)
    need(pos == len(nodes))
    return root


def compile_tree(expr, cols, floating):
    count = 0

    def build(node, depth):
        nonlocal count
        count += 1
        need(count <= 64 and depth <= 8 and isinstance(node, dict), "EXPRESSION_LIMIT")
        if "column" in node:
            fields(node, ["column"])
            c = cols[node["column"]]
            need(not censored(c), "CENSORED", "Preserve censoring and use an appropriate model.")
            need(unit(c) != "mixed", "UNIT")
            return c["type"], unit(c), lambda r: r[c["id"]]
        if "literal" in node:
            fields(node, ["literal", "type"], ["unit"])
            t = node["type"]
            need(t in ("decimal", "text", "bool"))
            v = node["literal"]
            if t == "decimal":
                m = NUMBER.fullmatch(v) if isinstance(v, str) and len(v) <= 64 else None
                need(
                    m
                    and abs(int(m.group(1) or 0)) <= 308
                    and valid_unit(unit(node))
                    and unit(node) != "mixed",
                    "LITERAL",
                )
                v = Decimal(v)
                _, digits, exp = v.as_tuple()
                trailing = len(digits)
                while trailing and not digits[trailing - 1]:
                    trailing -= 1
                scale = max(0, -exp - (len(digits) - trailing))
                need(
                    not v or max(0, v.adjusted() + 1) + scale <= 38,
                    "LITERAL",
                    "Use an exact decimal with at most 38 digits.",
                )
            else:
                need(type(v) is (bool if t == "bool" else str) and "unit" not in node, "LITERAL")
            return t, unit(node), lambda _: v
        fields(node, ["op", "args"], ["power"])
        op = node["op"]
        need((op == "pow") == ("power" in node) and type(node["args"]) is list)
        size = arity(op)
        need(len(node["args"]) == size)
        args = [build(n, depth + 1) for n in node["args"]]
        t, u, left = args[0]
        if op in ("isNull", "notNull"):
            return "bool", "", lambda r: (left(r) is None) == (op == "isNull")
        if op == "if":
            need(t == "bool" and args[1][:2] == args[2][:2], "DIMENSION")
            need(args[1][0] not in ("category", "ordered"), "TYPE", "Use an explicit category recode.")

            def choose(r):
                cond = left(r)
                return None if cond is None else args[1 if cond else 2][2](r)

            return *args[1][:2], choose
        if size == 2:
            s, v, right = args[1]
            if op in ("and", "or"):
                need(t == s == "bool")

                def logic(r):
                    x, y = left(r), right(r)
                    return None if x is None or y is None else (x and y if op == "and" else x or y)

                return "bool", "", logic
            if op in ("eq", "ne", "lt", "le", "gt", "ge"):
                need(
                    u == v
                    and (
                        t == s
                        or t in NUMBERS
                        and s in NUMBERS
                        or t in ("id", "text", "category", "ordered")
                        and s == "text"
                    ),
                    "DIMENSION",
                )

                order = None
                if op not in ("eq", "ne") and t in ("ordered", "category"):
                    need(
                        t == "ordered" and "column" in node["args"][0],
                        "LEVELS",
                        "Review an ordered dictionary for inequalities.",
                    )
                    levels = cols[node["args"][0]["column"]]["levels"]
                    second = node["args"][1]
                    if "column" in second:
                        need(cols[second["column"]].get("levels") == levels, "LEVELS")
                    else:
                        need(second.get("literal") in levels, "LEVELS")
                    order = {k: i for i, k in enumerate(levels)}

                def compare(r):
                    x, y = left(r), right(r)
                    if x is None or y is None:
                        return None
                    if t in NUMBERS:
                        x, y = Decimal(str(x)), Decimal(str(y))
                    if order is not None:
                        x, y = order[x], order[y]
                    return test(op, x, y)

                return "bool", "", compare
        need(t in NUMBERS and (size == 1 or s in NUMBERS), "TYPE")
        need(t != "float64" and (size == 1 or s != "float64") or floating, "FLOAT_REVIEW")
        if op in ("add", "sub"):
            out = add_units(op, u, v)
        elif op in ("mul", "div"):
            out = product(u, v) if op == "mul" else quotient(u, v)
            need(op != "div" or floating, "FLOAT_REVIEW")
        elif op == "pow":
            n = node["power"]
            need(type(n) is int and -3 <= n <= 3, "POWER")
            need(n >= 0 or floating, "FLOAT_REVIEW")
            out = power_unit(u, n)
        elif op == "abs":
            multiplicative(u)
            out = u
        elif op == "sqrt":
            need(floating, "FLOAT_REVIEW")
            out = root_unit(u)
        else:
            need(op in ("log", "exp") and u == "1" and floating, "DIMENSION")
            out = "1"

        def calculate(r):
            values = [p[2](r) for p in args]
            if None in values:
                return None
            x, *other = map(real if floating else lambda a: Decimal(str(a)), values)
            if op == "add":
                return x + other[0]
            if op == "sub":
                return x - other[0]
            if op in ("mul", "div"):
                result = x * other[0] if op == "mul" else x / other[0]
                need(result or not x or not other[0], "DOMAIN")
                return result
            if op == "abs":
                return abs(x)
            if op == "pow":
                need(x or n > 0, "DOMAIN")
                result = x**n
                need(result or not x, "DOMAIN")
                return result
            if op == "sqrt":
                return math.sqrt(x)
            if op == "log":
                return math.log(x)
            if op == "exp":
                result = math.exp(x)
                need(result > 0, "DOMAIN")
                return result
            raise ValueError()

        def compute(r):
            value = calculate(r)
            if value is not None and floating:
                need(math.isfinite(value), "DOMAIN")
            return value

        return "float64" if floating else "decimal", out, compute

    result = build(expr, 1)
    return *result, count
