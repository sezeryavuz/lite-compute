# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
import math
import re
import struct

MIB = 1 << 20


class Reject(Exception):
    def __init__(self, code, message, column="", records=()):
        super().__init__(code)
        self.error = dict(
            code=code, message=message, column=column, records=list(records)[:64], retryable=False
        )


def need(ok, code="RECIPE", message="Review method options, types and input columns.", **kwargs):
    if not ok:
        raise Reject(code, message, **kwargs)


def fields(obj, required, optional=()):
    need(type(obj) is dict and set(required) <= obj.keys() <= set(required) | set(optional))


def canonical(x):
    return json.dumps(
        x, separators=(",", ":"), sort_keys=True, allow_nan=False, ensure_ascii=False
    ).encode()


def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()


def real(value):
    x = float(value)
    need(math.isfinite(x), "NONFINITE", "A finite number is required.")
    return x


def exact_bits(x):
    if isinstance(x, float):
        return {"f64": struct.pack(">d", real(x)).hex()}
    if isinstance(x, dict):
        return {k: exact_bits(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [exact_bits(v) for v in x]
    return x


def unit(c):
    return c.get("unit", "")


def identifier(s):
    return isinstance(s, str) and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}", s)
