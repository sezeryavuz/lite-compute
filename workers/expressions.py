# SPDX-License-Identifier: Apache-2.0
"""Closed, unit-checked row expressions. No evaluation of source text."""

import math
from decimal import Decimal, Inexact, localcontext

from common import fields, need, real, unit
from readers import NUMBERS, censored

# Canonical dimension, multiplier and offset relative to a common base.
CONVERSIONS = {
    "m": ("length", "1", "0"),
    "cm": ("length", ".01", "0"),
    "mm": ("length", ".001", "0"),
    "s": ("time", "1", "0"),
    "ms": ("time", ".001", "0"),
    "min": ("time", "60", "0"),
    "mV": ("voltage", ".001", "0"),
    "uV": ("voltage", ".000001", "0"),
    "µV": ("voltage", ".000001", "0"),
    "V": ("voltage", "1", "0"),
    "g/L": ("concentration", "1", "0"),
    "mg/L": ("concentration", ".001", "0"),
    "ug/L": ("concentration", ".000001", "0"),
    "µg/L": ("concentration", ".000001", "0"),
    "K": ("temperature", "1", "0"),
    "°C": ("temperature", "1", "273.15"),
    "deltaC": ("temperature change", "1", "0"),
    "deltaK": ("temperature change", "1", "0"),
}


def convert_unit(v, old, new):
    need(old in CONVERSIONS and new in CONVERSIONS, "UNIT", "Review the unit registry.")
    a, x, y = CONVERSIONS[old]
    b, u, w = CONVERSIONS[new]
    need(a == b, "DIMENSION", "Incompatible physical dimensions.")
    if v is None:
        return None
    with localcontext() as ctx:
        ctx.prec = 90
        ctx.traps[Inexact] = True
        return (Decimal(str(v)) * Decimal(x) + Decimal(y) - Decimal(w)) / Decimal(u)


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


def product(a, b):
    return b if a == "1" else a if b == "1" else a + "*" + b


def quotient(a, b):
    return "1" if a == b else a if b == "1" else a + "/" + b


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
                need(isinstance(v, str) and len(v) <= 64 and unit(node))
                v = Decimal(v)
                need(v.is_finite() and -38 <= v.adjusted() <= 37)
            else:
                need(type(v) is (bool if t == "bool" else str))
            return t, unit(node), lambda _: v
        fields(node, ["op", "args"], ["power"])
        op = node["op"]
        arity = (
            1
            if op in ("abs", "sqrt", "log", "exp", "pow", "isNull", "notNull")
            else 3
            if op == "if"
            else 2
        )
        need(len(node["args"]) == arity)
        args = [build(n, depth + 1) for n in node["args"]]
        t, u, left = args[0]
        if op in ("isNull", "notNull"):
            return "bool", "", lambda r: (left(r) is None) == (op == "isNull")
        if op == "if":
            need(t == "bool" and args[1][:2] == args[2][:2], "DIMENSION")

            def choose(r):
                cond = left(r)
                return None if cond is None else args[1 if cond else 2][2](r)

            return *args[1][:2], choose
        if arity == 2:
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

                def compare(r):
                    x, y = left(r), right(r)
                    if x is None or y is None:
                        return None
                    if t in NUMBERS:
                        x, y = Decimal(str(x)), Decimal(str(y))
                    return test(op, x, y)

                return "bool", "", compare
        need(t in NUMBERS and (arity == 1 or s in NUMBERS), "TYPE")
        need(t != "float64" and (arity == 1 or s != "float64") or floating, "FLOAT_REVIEW")
        if op in ("add", "sub"):
            need(u == v and not (u in ("K", "°C") and op == "add"), "DIMENSION")
            out = {"K": "deltaK", "°C": "deltaC"}.get(u, u)
        elif op in ("mul", "div"):
            need(not {"°C", "K"}.intersection([u, v]), "ABSOLUTE_TEMPERATURE")
            out = product(u, v) if op == "mul" else quotient(u, v)
            need(op != "div" or floating, "FLOAT_REVIEW")
        elif op == "pow":
            n = node["power"]
            need(type(n) is int and -3 <= n <= 3 and (n >= 0 or floating))
            out = "1" if u == "1" or n == 0 else u if n == 1 else u + "^" + str(n)
        elif op == "abs":
            out = u
        elif op == "sqrt":
            need(floating and (u == "1" or u.endswith("^2")), "DIMENSION")
            out = "1" if u == "1" else u[:-2]
        else:
            need(op in ("log", "exp") and u == "1" and floating, "DIMENSION")
            out = "1"

        def compute(r):
            values = [p[2](r) for p in args]
            if None in values:
                return None
            x, *other = map(real if floating else lambda a: Decimal(str(a)), values)
            if op == "add":
                return x + other[0]
            if op == "sub":
                return x - other[0]
            if op == "mul":
                return x * other[0]
            if op == "div":
                return x / other[0]
            if op == "abs":
                return abs(x)
            if op == "pow":
                return x**n
            if op == "sqrt":
                return math.sqrt(x)
            if op == "log":
                return math.log(x)
            if op == "exp":
                return math.exp(x)
            raise ValueError()

        return "float64" if floating else "decimal", out, compute

    result = build(expr, 1)
    return *result, count
