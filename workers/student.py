# SPDX-License-Identifier: Apache-2.0
"""Student distribution evaluations at large magnitudes and small tail areas.

These routines serve the distribution calculator. The statistics used in
other procedures keep their separately versioned inference contracts.
"""

import math
import sys

import numpy as np
from common import need
from scipy import optimize, special

WIDE = 2.0**480
LOG_MIN = math.log(sys.float_info.min)
LOG_MAX = math.log(sys.float_info.max)
HALF = math.log(0.5)


def shape(df):
    a = df / 2
    need(a > 0, "NUMERICAL_FAILURE")
    # log(a B(a,1/2)). Use Gamma(1+a) near zero to avoid cancellation.
    if a < 1:
        log_norm = math.fsum([special.gammaln(1 + a), special.gammaln(0.5), -special.gammaln(0.5 + a)])
    else:
        log_norm = math.log(a) + float(special.betaln(a, 0.5))
    need(math.isfinite(log_norm), "NUMERICAL_FAILURE")
    return log_norm


def log_ratio(x, df):
    # log z, z = df/(df+x²). Neither x² nor z must fit in binary64.
    u = 2 * math.log(abs(x)) - math.log(df)
    return -max(u, 0.0) - math.log1p(math.exp(-abs(u)))


def log_tail(x, df, log_norm):
    """Log of the smaller tail for positive |x|."""
    if abs(x) < WIDE:
        p = float(special.stdtr(df, -abs(x)))
        if p > 1e-250:
            return math.log(p)
    log_z = log_ratio(x, df)
    # In the defining beta integral, 1 <= (1-t)^(-1/2) <=
    # (1-z)^(-1/2). At z<=exp(-40) the log correction is < 3e-18.
    correction = 0.0
    if log_z > -40:
        z = math.exp(log_z)
        need(z < 1, "NUMERICAL_FAILURE")
        a = df / 2
        factor = float(special.hyp2f1(a, 0.5, a + 1, z))
        need(1 <= factor <= (1 + 1e-12) / math.sqrt(1 - z), "NUMERICAL_FAILURE")
        correction = math.log(factor)
    p = math.fsum([HALF, df / 2 * log_z, -log_norm, correction])
    need(math.isfinite(p) and p <= 0, "NUMERICAL_FAILURE")
    return p


def scaled_result(row, fn, df):
    x = float(row["input"])
    log_norm = shape(df)
    if fn == "pdf":
        logp = math.fsum([math.log(df) / 2, HALF, -log_norm, (df / 2 + 0.5) * log_ratio(x, df)])
        need(math.isfinite(logp), "NUMERICAL_FAILURE")
    else:
        logp = log_tail(x, df, log_norm)
        if (x > 0) != (fn == "sf"):
            row["value"] = -math.expm1(logp)
            return
    if logp < LOG_MIN:
        row.update(value=None, logValue=logp, reason="Below normal binary64 range")
    else:
        row["value"] = math.exp(logp)
        if row["value"] < 1e-8:
            row["logValue"] = logp


def inverse(p, df, log_norm):
    """Magnitude of the cutoff with smaller tail p. Check by forward evaluation."""
    a = df / 2
    logp = math.log(p)
    # Upper bound on log z by retaining the constant integrand factor.
    high = math.fsum([math.log(2 * p), log_norm]) / a
    if high < -40 and high - math.log(a) < -40:
        # log z lies in [high+log1p(-exp(high))/(2a), high].
        # The omitted correction to log |t| is bounded by 4e-18.
        log_x = (math.log(df) - high) / 2
        need(log_x <= LOG_MAX, "NUMERICAL_FAILURE", "Student cutoff exceeds binary64 range.")
        x = math.exp(log_x)
    elif logp < LOG_MIN:
        # Inverting a subnormal directly can lose most significant
        # bits. Bracket a positive solution in log magnitude instead.
        def residual(log_x):
            return log_tail(math.exp(log_x), df, log_norm) - logp

        try:
            root, report = optimize.brentq(
                residual, 0.0, LOG_MAX, xtol=1e-13, rtol=4e-15, maxiter=128, full_output=True, disp=False
            )
        except (ValueError, RuntimeError):
            need(False, "NUMERICAL_FAILURE", "Unable to bracket a finite Student cutoff.")
        need(
            report.converged and 0 <= root <= LOG_MAX,
            "NUMERICAL_FAILURE",
            "Student cutoff did not converge.",
        )
        x = math.exp(root)
    else:
        z = float(special.betaincinv(a, 0.5, 2 * p))
        need(0 < z <= 1, "NUMERICAL_FAILURE", "Student inverse beta did not resolve the smaller tail.")
        other = 1 - z if z <= 0.5 else float(special.betainccinv(0.5, a, 2 * p))
        need(0 < other <= 1, "NUMERICAL_FAILURE")
        x = math.sqrt(df) * math.sqrt(other) / math.sqrt(z)
    need(math.isfinite(x) and x > 0, "NUMERICAL_FAILURE")
    check = log_tail(x, df, log_norm)
    need(
        abs(check - logp) <= 1e-8,
        "NUMERICAL_FAILURE",
        "Student cutoff failed the forward probability check.",
    )
    return x


def cutoffs(dist, df, targets):
    small = np.minimum(targets, 1 - targets)
    use_beta = (small < 1e-8) | (df < 0.25)
    result = np.empty_like(targets)
    ordinary = ~use_beta
    result[ordinary] = dist.ppf(targets[ordinary])
    result[targets == 0.5] = 0.0
    if use_beta.any():
        log_norm = shape(df)
        for i in np.flatnonzero(use_beta & (targets != 0.5)):
            x = inverse(float(small[i]), df, log_norm)
            result[i] = -x if targets[i] < 0.5 else x
    return result
