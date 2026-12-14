# SPDX-License-Identifier: Apache-2.0
"""Preserve finite tails when intermediate sums, products or ratios do not fit."""

import math
import sys

import numpy as np
from common import need
from normal_cutoff import cutoff
from scipy import special

LOG_MIN = math.log(sys.float_info.min)
LOG_MAX = math.log(sys.float_info.max)
LOG_HALF = math.log(0.5)
LOG_NORMAL = -0.5 * math.log(2 * math.pi)
EDGE = 2.0**200


def pending(x, family, fn):
    if family == "norm":
        return np.ones(len(x), dtype=bool)
    if fn != "ppf":
        if family == "f":
            return (x > EDGE) | ((x > 0) & (x < 1 / EDGE))
        if family == "chisq":
            return (x > 0) & (x < 1 / EDGE)
    return np.zeros(len(x), dtype=bool)


def from_log(row, ell):
    need(math.isfinite(ell) and ell <= LOG_MAX, "NUMERICAL_FAILURE")
    if ell < LOG_MIN:
        row.update(value=None, logValue=ell, reason="Below normal binary64 range")
        return
    row["value"] = math.exp(ell)
    if row["value"] < 1e-8:
        row["logValue"] = ell


def normal(row, fn, location, scale):
    x = float(row["input"])
    if fn == "ppf":
        row["value"] = cutoff(x, location, scale)
        return
    diff = x - location
    # Subtraction overflows only with opposite signs. In that case an
    # initial division by the large common scale cannot cause cancellation.
    z = diff / scale if math.isfinite(diff) else x / scale - location / scale
    if fn == "pdf":
        from_log(row, math.fsum((LOG_NORMAL, -math.log(scale), -(z / 2) * z)))
        return
    tail = z if fn == "cdf" else -z
    p = float(special.ndtr(tail))
    need(0 <= p <= 1, "NUMERICAL_FAILURE")
    if tail >= -26:
        check = math.erfc(-tail / math.sqrt(2)) / 2
        need(p > 0 and abs(p - check) <= check * 1e-11, "NUMERICAL_FAILURE")
        if p < 1e-8:
            ell = float(special.log_ndtr(tail))
            need(abs(ell - math.log(check)) <= 1e-10, "NUMERICAL_FAILURE")
            row["logValue"] = ell
        row["value"] = p
        return

    # Use a separate check of log Q(z) from repeated integration
    # by parts. For z > 26 the term after z^-16 is below 2e-18.
    z = -tail
    r = (1 / z) ** 2
    term = 1.0
    correction = []
    for k in range(1, 9):
        term *= (1 - 2 * k) * r
        correction.append(term)
    expected = math.fsum((LOG_NORMAL, -(z / 2) * z, -math.log(z), math.log1p(math.fsum(correction))))
    ell = float(special.log_ndtr(tail))
    need(
        math.isfinite(expected)
        and math.isfinite(ell)
        and abs(ell - expected) <= max(1e-10, 8 * math.ulp(expected)),
        "NUMERICAL_FAILURE",
    )
    if p < sys.float_info.min:
        need(ell < LOG_MIN + 1e-10, "NUMERICAL_FAILURE")
        from_log(row, ell)
    else:
        need(abs(math.log(p) - ell) <= 1e-10, "NUMERICAL_FAILURE")
        row.update(value=p, logValue=ell)


def probability(row, ell, complement):
    # The small-argument integral is strictly between zero and one.
    need(math.isfinite(ell) and ell < 0, "NUMERICAL_FAILURE")
    if complement:
        from_log(row, math.log(-math.expm1(ell)))
    else:
        from_log(row, ell)


# Use the convergent series for log Gamma(1+a) through a^4. At
# a <= 2^-10 the omitted absolute log term divided by a is below
# 2e-13. This matters in an inverse, which divides the result by a.
TINY_SHAPE = 2.0**-10
EULER = 0.57721566490153286061
ZETA_2 = math.pi**2 / 6
ZETA_3 = 1.2020569031595942854
ZETA_4 = math.pi**4 / 90


def gamma_normalizer(a):
    if a > TINY_SHAPE:
        return float(special.gammaln(1 + a))
    return a * (-EULER + a * (ZETA_2 / 2 + a * (-ZETA_3 / 3 + a * ZETA_4 / 4)))


def beta_normalizer(a, b):
    """Log(a B(a,b)), retaining small departures from one.

    Move both gamma arguments away from zero using the recurrence.
    The change in log Gamma(1+b) over a is expanded using its
    derivatives. At order n >= 2 the two zeta terms differ by no
    more than zeta(n), so the same absolute error bound applies.
    """
    if b == 1:
        return 0.0
    if a > TINY_SHAPE:
        return math.fsum([math.log(a), float(special.betaln(a, b))])
    start = 1 + b
    shift = math.log1p(a / b) if a <= b else math.fsum([math.log(a), -math.log(b), math.log1p(b / a)])
    second = (ZETA_2 - float(special.zeta(2, start))) / 2
    third = (float(special.zeta(3, start)) - ZETA_3) / 3
    fourth = (ZETA_4 - float(special.zeta(4, start))) / 4
    diff = math.fsum([-EULER, -float(special.digamma(start)), a * (second + a * (third + a * fourth))])
    return math.fsum([shift, a * diff])


def beta_interior(row, small, a, b, complement):
    # An extreme x and a tiny degree of freedom can balance each
    # other. In that case the beta argument is an interior point.
    z = math.exp(small)
    need(sys.float_info.min <= z <= 0.5, "NUMERICAL_FAILURE")
    routine = special.betaincc if complement else special.betainc
    p = float(routine(a, b, z))
    need(
        sys.float_info.min <= p <= 1,
        "NUMERICAL_FAILURE",
        "The transformed F probability is unresolved at this precision.",
    )
    row["value"] = p
    if p < 1e-8:
        row["logValue"] = math.log(p)


def f_tail(row, fn, first, second):
    x = float(row["input"])
    a, b = first / 2, second / 2
    need(a > 0 and b > 0, "NUMERICAL_FAILURE")
    logx = math.log(x)
    # Use whichever of ax/(ax+b) and b/(ax+b) is smaller. The latter
    # exchanges the beta shapes and gives the upper probability.
    ratio = math.fsum([math.log(a), logx, -math.log(b)])
    upper = ratio > 0
    if upper:
        a, b = b, a
    loglarge = -math.log1p(math.exp(-abs(ratio)))
    logsmall = loglarge - abs(ratio)
    logbeta = float(special.betaln(a, b))
    need(math.isfinite(logbeta), "NUMERICAL_FAILURE")
    if fn == "pdf":
        from_log(row, math.fsum([a * logsmall, b * loglarge, -logx, -logbeta]))
        return
    # On [0,z] the multiplier (1-t)^(b-1) stays between 1 and
    # (1-z)^(b-1). Guard the resulting log error before omitting it.
    bound = logsmall + math.log(max(b, 1.0))
    complement = upper != (fn == "sf")
    if bound >= -40:
        beta_interior(row, logsmall, a, b, complement)
        return
    # For the small complementary probability the error is smaller
    # still. The integral weights the leading perturbation by a/(1+a).
    ell = math.fsum([a * logsmall, -beta_normalizer(a, b)])
    probability(row, ell, complement)


def chi_tail(row, fn, df):
    a = df / 2
    need(a > 0, "NUMERICAL_FAILURE")
    logx = math.log(float(row["input"]))
    base = a * (logx + LOG_HALF)
    # Here 0 < x < 2^-200. The omitted log factor lies in [-x/2,0].
    if fn == "pdf":
        from_log(row, math.fsum([base, -logx, -float(special.gammaln(a))]))
        return
    ell = math.fsum([base, -gamma_normalizer(a)])
    probability(row, ell, fn == "sf")


def compute(row, family, fn, parameters):
    if family == "norm":
        normal(row, fn, *parameters)
    elif family == "f":
        f_tail(row, fn, *parameters)
    else:
        need(family == "chisq", "NUMERICAL_FAILURE")
        chi_tail(row, fn, *parameters)


def verify_cutoffs(y, targets, family, parameters):
    """Near zero a positive library result can be a repeated lower limit.

    Recover the inverse from the leading integral only where its multiplier
    changes log x by less than exp(-40). Then require the rounded cutoff
    to reproduce the requested log probability.
    """
    for index in np.flatnonzero(y < 1 / EDGE):
        p = float(targets[index])
        logp = math.log(p)
        a = parameters[0] / 2
        need(a > 0, "NUMERICAL_FAILURE")
        if family == "f":
            b = parameters[1] / 2
            need(b > 0, "NUMERICAL_FAILURE")
            normalizer = beta_normalizer(a, b)
            logz = (logp + normalizer) / a
            need(logz + math.log(max(b, 1)) - math.log(min(a, 1)) < -40, "NUMERICAL_FAILURE")
            logq = math.fsum([logz, math.log(b), -math.log(a)])
        else:
            logq = (logp + gamma_normalizer(a)) / a - LOG_HALF
            need(logq - math.log(min(a, 1)) < -40, "NUMERICAL_FAILURE")
        need(math.isfinite(logq) and logq <= LOG_MAX, "NUMERICAL_FAILURE")
        q = float(y[index])
        if family == "f" and parameters == [1, 2]:
            # F(1,2): 2p²/(1−p²). Double before multiplying to retain
            # even the last representable powers of two.
            q = (2 * p) * p / (1 - p * p)
        elif q <= 0 or abs(math.log(q) - logq) > 1e-11:
            q = math.exp(logq)
        need(
            q > 0 and math.isfinite(q),
            "NUMERICAL_FAILURE",
            "The positive cutoff is outside the representable range.",
        )
        if a <= TINY_SHAPE:
            # Near probability one a coarse cutoff can pass a check
            # of the CDF alone. Also require relative resolution of q.
            need(
                abs(math.log(q) - logq) <= 1e-10,
                "NUMERICAL_FAILURE",
                "The positive cutoff loses precision after rounding.",
            )
        check = dict(input=q)
        compute(check, family, "cdf", parameters)
        recovered = check["logValue"] if "logValue" in check else math.log(check["value"])
        need(
            abs(recovered - logp) <= 1e-8,
            "NUMERICAL_FAILURE",
            "The rounded cutoff does not recover its probability.",
        )
        y[index] = q
