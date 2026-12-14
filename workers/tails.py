# SPDX-License-Identifier: Apache-2.0
"""Logarithmic evaluation when a library tail loses binary64 precision."""

import math
import sys

from scipy import special


def exact_zero(family, fn, x, p):
    if family == "binom":
        trials, chance = p
        if fn == "sf":
            return x == trials or chance == 0
        if fn == "cdf":
            return chance == 1 and x < trials
        return (chance == 0 and x != 0) or (chance == 1 and x != trials)
    if family == "pois" and p[0] == 0:
        return fn == "sf" or fn == "pmf" and x > 0
    if family in ("chisq", "f") and x == 0:
        return fn == "cdf" or fn == "pdf" and p[0] > 2
    return False


def log_beta_lower(a, b, z):
    # DLMF 8.17.8. This form has positive series terms for 0 < z < 1.
    if not 0 < z < 1:
        return -math.inf
    factor = special.hyp2f1(1, a + b, a + 1, z)
    if not 0 < factor < math.inf:
        return -math.inf
    return math.fsum(
        (a * math.log(z), b * math.log1p(-z), -math.log(a), -special.betaln(a, b), math.log(factor))
    )


def log_gamma_tail(a, z, upper):
    # DLMF 8.5.1 and 8.5.3. Factor the exponential before conversion.
    if z <= 0:
        return -math.inf
    factor = special.hyperu(1, a + 1, z) if upper else special.hyp1f1(1, a + 1, z) / a
    if not 0 < factor < math.inf:
        return -math.inf
    return math.fsum((a * math.log(z), -z, -special.gammaln(a), math.log(factor)))


def log_survival_f(x, first, second):
    return log_beta_lower(second / 2, first / 2, second / (second + first * x))


def log_student_two_sided(x, df):
    return log_beta_lower(df / 2, 0.5, df / (df + x * x))


def recover(family, fn, x, p):
    upper = fn == "sf"
    if family == "t" and (x > 0) == upper:
        return log_student_two_sided(x, p[0]) - math.log(2)
    if family == "chisq":
        return log_gamma_tail(p[0] / 2, x / 2, upper)
    if family == "pois":
        return log_gamma_tail(x + 1, p[0], not upper)
    if family == "binom":
        n, prob = p
        return log_beta_lower(x + 1, n - x, prob) if upper else log_beta_lower(n - x, x + 1, 1 - prob)
    if family == "f" and x > 0:
        return log_survival_f(x, *p) if upper else log_survival_f(1 / x, p[1], p[0])
    return -math.inf


def preserve(row, family, fn, p, dist):
    x = float(row["input"])
    value = float(row["value"])
    if fn == "ppf" or value >= 1e-8:
        return
    if value == 0 and exact_zero(family, fn, x, p):
        row["boundary"] = True
        return
    approximate = value < sys.float_info.min
    log = getattr(dist, "log" + fn)(x)
    if approximate and fn in ("sf", "cdf") and family != "norm":
        fallback = recover(family, fn, x, p)
        if math.isfinite(fallback):
            log = fallback
        elif value and log == math.log(value):
            log = -math.inf
    if approximate:
        row["value"] = None
        row["reason"] = "Below normal binary64 range"
    if math.isfinite(log):
        row["logValue"] = float(log)
    elif approximate:
        row["reason"] = "Tail unresolved at this precision"
    else:
        row["logValue"] = math.log(value)
