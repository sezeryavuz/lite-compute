"""Offline gross monthly service estimates. See docs/operations/hosting.md."""

# SPDX-License-Identifier: Apache-2.0
import json
import sys
from decimal import Decimal as D
from fractions import Fraction as F

# Published monthly units, checked 2026-12-13. Recheck before budgeting.
# https://docs.railway.com/pricing/plans
rates = dict(ram=F(10), cpu=F(20), disk=F("0.15"), backups=F("0.15"), outbound=F("0.05"))


def calculate(row):
    if not isinstance(row, dict) or row.keys() != rates.keys():
        raise ValueError("Expected mean ram, cpu, disk, backups and total outbound")
    parts = {}
    for key, rate in rates.items():
        n = row[key]
        if (
            not isinstance(n, (F, D))
            or isinstance(n, D)
            and not n.is_finite()
            or not 0 <= n <= 1_000_000
            or (isinstance(n, D) and abs(n.as_tuple().exponent) > 24)
        ):
            raise ValueError("Invalid nonnegative decimal")
        parts[key] = F(n) * rate
    return parts, sum(parts.values())


def scenarios():
    normal = dict(ram=F("0.20"), cpu=F("0.02"), disk=F("1.20"), backups=F("0.80"), outbound=F(2))
    busy = dict(
        ram=(29 * normal["ram"] + F("0.80")) / 30,
        cpu=(29 * normal["cpu"] + F("0.32")) / 30,
        disk=F("1.30"),
        backups=F("0.90"),
        outbound=normal["outbound"] + 3,
    )
    return {"ordinary": normal, "busy": busy}


def report(label, row):
    parts, total = calculate(row)
    values = {key: str(D(n.numerator) / D(n.denominator)) for key, n in parts.items()}
    values["grossUSD"] = f"{D(total.numerator) / D(total.denominator):.2f}"
    print(label, json.dumps(values))
    return total


def unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("Duplicate key")
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["--stdin"]:
        try:
            b = sys.stdin.buffer.read(1025)
            if len(b) > 1024:
                raise ValueError("Unexpected input")
            report("custom", json.loads(b, parse_int=D, parse_float=D, object_pairs_hook=unique))
        except (ValueError, ArithmeticError, RecursionError):
            sys.exit("Expected one small JSON object with five nonnegative decimal values.")
    elif sys.argv[1:]:
        sys.exit("Run without arguments for examples or --stdin for local values.")
    else:
        totals = [report(k, row) for k, row in scenarios().items()]
        assert totals == [F("2.80"), F("3.38")]
