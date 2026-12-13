# SPDX-License-Identifier: Apache-2.0
"""Declared units, exact conversions and conservative algebra for expressions."""

import re
from decimal import Decimal, Inexact, localcontext

from common import need

ABSOLUTE = {"K": "deltaK", "°C": "deltaC"}
ATOM = re.compile(r"[A-Za-zµμ°%0-9][A-Za-zµμ°%0-9._-]*")
EXPONENT = re.compile(r"\^-?[1-9][0-9]?")


def valid_unit(name, *, stored=False):
    """Check grouping without inferring the meaning of unfamiliar symbols."""
    if not isinstance(name, str) or not 1 <= len(name) <= 32:
        return False

    def expression(pos):
        while pos < len(name):
            if name[pos] == "(":
                pos = expression(pos + 1)
                if pos < 0 or pos >= len(name) or name[pos] != ")":
                    return -1
                pos += 1
            elif token := ATOM.match(name, pos):
                if not stored and token.group() in {*ABSOLUTE, "mixed"} and name != token.group():
                    return -1
                pos = token.end()
            else:
                return -1
            if power := EXPONENT.match(name, pos):
                pos = power.end()
            if pos >= len(name) or name[pos] not in "*/":
                return pos
            pos += 1
        return -1

    return expression(0) == len(name)


def difference(u):
    return ABSOLUTE.get(u, u)


def add_units(op, u, v):
    if u == v:
        need(
            u not in ABSOLUTE or op == "sub", "DIMENSION", "Two absolute temperatures can be subtracted."
        )
        return difference(u)
    if u in ABSOLUTE and difference(u) == v:
        return u
    if op == "add" and v in ABSOLUTE and difference(v) == u:
        return v
    need(False, "DIMENSION", "Convert to matching units before arithmetic.")


def multiplicative(*units):
    need(
        not any(u in ABSOLUTE for u in units),
        "ABSOLUTE_TEMPERATURE",
        "Use temperature differences for this calculation.",
    )


def grouped(u):
    return u if ATOM.fullmatch(u) else "(" + u + ")"


def power_unit(u, n):
    multiplicative(u)
    return "1" if u == "1" or n == 0 else u if n == 1 else grouped(u) + "^" + str(n)


def root_unit(u):
    if u == "1":
        return "1"
    need(u.endswith("^2"), "DIMENSION")
    base = u[:-2]
    if ATOM.fullmatch(base):
        return base
    need(
        base.startswith("(") and base.endswith(")") and valid_unit(base[1:-1]),
        "DIMENSION",
        "Use the square of the entire unit.",
    )
    return base[1:-1]


def product(a, b):
    multiplicative(a, b)
    if a == b:
        return power_unit(a, 2)
    return b if a == "1" else a if b == "1" else a + "*" + grouped(b)


def quotient(a, b):
    multiplicative(a, b)
    return "1" if a == b else a if b == "1" else a + "/" + grouped(b)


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


def convert_unit(v, old, new, record):
    need(old in CONVERSIONS and new in CONVERSIONS, "UNIT", "Review the unit registry.")
    a, x, y = CONVERSIONS[old]
    b, u, w = CONVERSIONS[new]
    need(a == b, "DIMENSION", "Incompatible physical dimensions.")
    if old not in record:
        record[old] = dict(factor=x, offset=str(Decimal(y) - Decimal(w)), divisor=u)
    if v is None:
        return None
    with localcontext() as ctx:
        ctx.prec = 90
        ctx.traps[Inexact] = True
        return (Decimal(str(v)) * Decimal(x) + Decimal(y) - Decimal(w)) / Decimal(u)
