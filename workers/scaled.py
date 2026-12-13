# SPDX-License-Identifier: Apache-2.0
"""Preserve finite tails when intermediate sums, products or ratios do not fit."""

import math
import sys

import numpy as np
from common import need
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
        # The unrounded product can exceed the floating-point range.
        score = float(special.ndtri(x))
        check = float(special.log_ndtr(-abs(score)))
        need(
            math.isfinite(score)
            and (score < 0) == (x < 0.5)
            and abs(check - math.log(min(x, 1 - x))) < 1e-8,
            "NUMERICAL_FAILURE",
        )
        row["value"] = math.fma(scale, score, location)
        need(math.isfinite(row["value"]), "NUMERICAL_FAILURE")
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
    if p < sys.float_info.min:
        from_log(row, float(special.log_ndtr(tail)))
    else:
        row["value"] = p
        if p < 1e-8:
            row["logValue"] = float(special.log_ndtr(tail))


def probability(row, ell, complement):
    # The small-argument integral is strictly between zero and one.
    need(math.isfinite(ell) and ell < 0, "NUMERICAL_FAILURE")
    if complement:
        from_log(row, math.log(-math.expm1(ell)))
    else:
        from_log(row, ell)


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
    need(bound < -40, "NUMERICAL_FAILURE", "The F tail needs a resolved beta argument.")
    norm = math.fsum([math.log(a), logbeta])
    ell = math.fsum([a * logsmall, -norm])
    # For tiny a, subtraction in the log normalizer can erase a small
    # complement. Withhold unresolved precision instead of a false zero.
    need(ell < -1e-8 or b == 1, "NUMERICAL_FAILURE")
    if b == 1:
        ell = a * logsmall
    probability(row, ell, upper != (fn == "sf"))


def chi_tail(row, fn, df):
    a = df / 2
    need(a > 0, "NUMERICAL_FAILURE")
    logx = math.log(float(row["input"]))
    base = a * (logx + LOG_HALF)
    # Here 0 < x < 2^-200. The omitted log factor lies in [-x/2,0].
    if fn == "pdf":
        from_log(row, math.fsum([base, -logx, -float(special.gammaln(a))]))
        return
    ell = math.fsum([base, -float(special.gammaln(a + 1))])
    need(ell < -1e-8, "NUMERICAL_FAILURE")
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
            normalizer = math.fsum([math.log(a), float(special.betaln(a, b))])
            logz = (logp + normalizer) / a
            need(logz + math.log(max(b, 1)) - math.log(min(a, 1)) < -40, "NUMERICAL_FAILURE")
            logq = math.fsum([logz, math.log(b), -math.log(a)])
        else:
            logq = (logp + float(special.gammaln(a + 1))) / a - LOG_HALF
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
        check = dict(input=q)
        compute(check, family, "cdf", parameters)
        recovered = check["logValue"] if "logValue" in check else math.log(check["value"])
        need(
            abs(recovered - logp) <= 1e-8,
            "NUMERICAL_FAILURE",
            "The rounded cutoff does not recover its probability.",
        )
        y[index] = q
