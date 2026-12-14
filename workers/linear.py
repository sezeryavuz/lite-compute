# SPDX-License-Identifier: Apache-2.0
"""Scaled least squares with independent QR and SVD solves and HC3 inference."""

import math

import numpy as np
from common import need, real, unit
from inference import LOG_MIN_NORMAL, probability
from reductions import exact_dot, origin
from scipy import linalg, special, stats
from units import difference, product, quotient


def design(a):
    r = a.r
    values = {}
    units = {}
    refs = r.get("references", {})
    for i in r["predictors"]:
        if i in refs:
            col = a.cols[i]
            labels = np.asarray(a.data[i], dtype=object)
            need(
                set(labels) == set(col["levels"]),
                "EMPTY_LEVEL",
                "Every declared model level must be observed.",
            )
            for level in col["levels"]:
                if level == refs[i]:
                    continue
                label = i + "[" + level + "]"
                values[label] = (labels == level).astype(np.float64)
                units[label] = "1"
        else:
            values[i] = a.vector(i)
            units[i] = unit(a.cols[i])
    for i in r.get("squares", []):
        need(i in r["predictors"] and i in values and i + "^2" not in values)
        with np.errstate(under="raise"):
            values[i + "^2"] = np.square(values[i])
        units[i + "^2"] = product(units[i], units[i])
    for term in r.get("interactions", []):
        need(type(term) is list and len(term) == 2 and term[0] != term[1])
        x, y = term
        need(x in values and y in values and x + "*" + y not in values and y + "*" + x not in values)
        with np.errstate(under="raise"):
            values[x + "*" + y] = values[x] * values[y]
        units[x + "*" + y] = product(units[x], units[y])
    need(len(values) < 32, "DESIGN_WIDTH")
    matrix = np.column_stack([np.ones(a.n), *values.values()])
    need(np.isfinite(matrix).all(), "NONFINITE")
    return (
        matrix,
        ["Intercept", *values.keys()],
        [a.unit, *[quotient(difference(a.unit), difference(u)) for u in units.values()]],
    )


def tail(t, df, robust):
    if robust:
        logp = math.log(2) + stats.norm.logsf(abs(t))
    else:
        logp = math.log(2) + stats.t.logsf(abs(t), df)
        if not math.isfinite(logp) or logp < LOG_MIN_NORMAL:
            # I_z(df/2,1/2) is the two-tailed Student probability. Evaluate
            # its log directly for subnormal and underflowed tails.
            logp = -math.inf
            z = df / (df + t * t)
            h = df / 2
            if 0 < z < 1:
                expansion = special.hyp2f1(h, 0.5, h + 1, z)
                if 0 < expansion < math.inf:
                    logp = h * math.log(z) - math.log(h) - special.betaln(h, 0.5) + math.log(expansion)
    return math.exp(logp), logp


def stationarity(x, residual):
    return np.array([math.fsum(col * residual) for col in x.T])


def refine(x, y, r, beta):
    """Two fixed QR corrections using compensated residuals and projections.

    The projection of a residual onto Q can be recovered from R' u = X' e.
    Then R delta = u. Do not form X'X or its inverse.
    """
    for _ in range(2):
        value = y.copy()
        compensation = np.zeros(len(y))
        for col, coef in zip(x.T, beta, strict=True):
            term = col * (-coef)
            total = value + term
            compensation += np.where(
                np.abs(value) >= np.abs(term), (value - total) + term, (term - total) + value
            )
            value = total
        score = stationarity(x, value + compensation)
        projected = linalg.solve_triangular(r, score, trans="T")
        beta = beta + linalg.solve_triangular(r, projected)
        need(np.isfinite(beta).all(), "NONFINITE")
    return beta


def shift(values):
    # Leave common magnitudes on their existing arithmetic path. Bound
    # the exponents before second moments and fourth-order products, even
    # when the response and predictors differ by many powers of two.
    largest = max(abs(float(values.min())), abs(float(values.max())))
    power = math.frexp(largest)[1] - 1
    return power if abs(power) > 200 else 0


def normalize(values, power):
    if not power:
        return
    working = np.ldexp(values, -power)
    need(
        np.array_equal(np.ldexp(working, power), values),
        "NUMERICAL_FAILURE",
        "Measurement range exceeds reversible binary scaling. Review the units.",
    )
    values[:] = working


def restore(value, power):
    if not power:
        return value
    # Scaling a nonzero answer back into the subnormal range can still
    # discard meaningful digits. Reject zeros, overflow and severe loss.
    original = float(value)
    result = math.ldexp(original, power)
    recovered = math.ldexp(result, -power)
    need(
        math.isfinite(result) and abs(recovered - original) <= 1e-11 * abs(original),
        "NUMERICAL_FAILURE",
        "The result cannot be represented reliably in the requested units. Rescale the data.",
    )
    return result


def balance(raw, y):
    powers = [0] + [shift(column) for column in raw.T[1:]]
    response = shift(y)
    # A common multiplier does not affect the raw condition number.
    # Avoid overflowing even the largest singular value on this check.
    down = max(0, max(powers) - 400)
    original = np.ldexp(raw, -down) if down else raw
    with np.errstate(over="ignore", divide="ignore"):
        condition = np.linalg.cond(original)
    for column, power in zip(raw.T, powers, strict=True):
        normalize(column, power)
    normalize(y, response)
    return condition, powers, response


def fit(a):
    raw, names, units = design(a)
    n, p = raw.shape
    need(n > p, "RESIDUAL_DF", "More independent units than design columns are required.")
    y = a.vector(a.y)
    eps = np.finfo(float).eps
    cutoff = max(n, p) * eps
    # Subtract a single exactly representable origin before estimating
    # each center. Keep the solve, residuals and covariance on this scale.
    raw_condition, powers, response = balance(raw, y)
    scale_info = {}
    if response or any(powers):
        a.warnings.append("BINARY_RESCALE")
        scale_info["workingExponents"] = {
            "response": response,
            "predictors": dict(zip(names[1:], powers[1:], strict=True)),
        }
    offsets = np.array([0.0, *[origin(raw[:, j]) for j in range(1, p)]])
    datum = origin(y)
    if datum or offsets.any():
        a.warnings.append("WORKING_ORIGIN")
        raw -= offsets
        y -= datum
    center = np.mean(raw, axis=0)
    scale = np.std(raw, axis=0)
    center[0] = 0.0
    scale[0] = 1.0
    need(np.all(scale > 0), "RANK_LOSS", "Remove or reconsider a constant design column.")
    x = (raw - center) / scale
    if not math.isfinite(raw_condition) or raw_condition > 1e8:
        a.warnings.append("RAW_SCALING")
    # Centre the response too, so a large common offset does not contaminate slopes.
    baseline = y.mean()
    b, _, rank, s = linalg.lstsq(x, y - baseline, cond=cutoff, lapack_driver="gelsd", check_finite=True)
    need(rank == p, "RANK_LOSS", "Inspect dependent predictors. No column was dropped.")
    cond = s[0] / s[-1]
    need(cond <= 1e12, "ILL_CONDITIONED", "Review nearly dependent predictors.")
    if cond > 1e8:
        a.warnings.append("SCALED_CONDITION")
    q, r = linalg.qr(x, mode="economic", check_finite=True)
    qr = linalg.solve_triangular(r, q.T @ (y - baseline))
    disagreement = linalg.norm(qr - b, ord=np.inf)
    bound = 128 * cutoff * cond * max(1.0, linalg.norm(b, ord=np.inf))
    need(
        disagreement <= bound,
        "SOLVER_DISAGREEMENT",
        "QR and SVD disagree beyond the scale-aware tolerance.",
    )
    if cond <= eps ** (-0.25):
        b = refine(x, y - baseline, r, b)
        qr = refine(x, y - baseline, r, qr)
        disagreement = linalg.norm(qr - b, ord=np.inf)
        need(disagreement <= bound, "SOLVER_DISAGREEMENT", "Corrected fits disagree.")
    b[0] += baseline
    back = np.diag(1 / scale)
    back[0, 1:] = -(center[1:] + offsets[1:]) / scale[1:]
    beta = back @ b
    if datum or offsets.any():
        # Combine location terms with a separate exact product accumulation.
        beta[0] = exact_dot(
            [1.0, 1.0, *(-offsets[1:]), *(-center[1:])], [float(b[0]), datum, *beta[1:], *beta[1:]]
        )
    fitted = x @ b
    residual = y - fitted
    orthogonality = linalg.norm(stationarity(x, residual), ord=np.inf)
    need(orthogonality <= 128 * cutoff * max(1.0, s[0] * linalg.norm(y)), "ORTHOGONALITY")
    sse = float(residual @ residual)
    tss = float((y - baseline) @ (y - baseline))
    df = n - p
    var = sse / df
    h = np.einsum("ij,ij->i", q, q)
    robust = a.kind == "hc3"
    if robust:
        need(np.all(1 - h > 1e-12), "LEVERAGE", "HC3 is undefined when leverage reaches one.")
        a.warnings.append("HC3_ASYMPTOTIC_NOT_CLUSTER_ROBUST")
    perfect = linalg.norm(residual) <= 16 * eps * max(linalg.norm(y), np.finfo(float).tiny)
    if perfect:
        a.warnings.append("ZERO_OR_UNRESOLVED_RESIDUAL_VARIANCE")
    if not tss:
        a.warnings.append("CONSTANT_RESPONSE_R2_UNDEFINED")
    a.warnings.append("CHECK_RESIDUALS_ORDER_AND_INFLUENCE")
    triangular = linalg.solve_triangular(r, np.eye(p))
    jacobian = back @ triangular
    if robust and not perfect:
        scaled = q * (residual / (1 - h))[:, None]
        cov = jacobian @ (scaled.T @ scaled) @ jacobian.T
    else:
        cov = var * (jacobian @ jacobian.T)
    coefficients = []
    critical = stats.norm.ppf(0.975) if robust else stats.t.ppf(0.975, df)
    for j, (name, coef, u) in enumerate(zip(names, beta, units)):
        # Keep the covariance and test statistic on their working scale.
        # Standard errors have the same dimension as their coefficients.
        exponent = response - powers[j]
        row = dict(term=name, estimate=real(restore(coef, exponent)), unit=u)
        if not perfect and cov[j, j] > 0:
            se = math.sqrt(cov[j, j])
            stat = coef / se
            row.update(
                se=restore(se, exponent),
                statistic=stat,
                interval=[
                    restore(coef - critical * se, exponent),
                    restore(coef + critical * se, exponent),
                ],
            )
            prob, logp = tail(stat, df, robust)
            probability(row, prob, logp)
        else:
            row.update(
                se=None, interval=None, reason="Residual variance or coefficient variance is unresolved."
            )
        coefficients.append(row)
    r2 = 1 - sse / tss if tss else None
    cook = np.full(n, np.nan)
    mask = (1 - h) > 1e-12
    if not perfect:
        cook[mask] = residual[mask] ** 2 / (p * var) * h[mask] / (1 - h[mask]) ** 2
    flags = (h > 2 * p / n) | (cook > 4 / n)
    z = np.empty(n)
    z[np.argsort(residual, kind="stable")] = special.ndtri((np.arange(n) + 0.5) / n)
    for record, yhat, err, lev, influence, flag, normal in zip(
        a.data["_id"], fitted, residual, h, cook, flags, z
    ):
        a.point(
            dict(
                record=record,
                fitted=restore(yhat + datum, response),
                **({"fittedFromOrigin": restore(yhat, response)} if datum else {}),
                residual=restore(err, response),
                leverage=lev,
                cook=influence if math.isfinite(influence) else None,
                influential=bool(flag),
                normalQuantile=normal,
            )
        )
    return dict(
        coefficients=coefficients,
        **scale_info,
        **(
            {
                "workingOrigins": {
                    "response": restore(datum, response),
                    "predictors": {
                        name: restore(offset, power)
                        for name, offset, power in zip(names[1:], offsets[1:], powers[1:], strict=True)
                    },
                }
            }
            if datum or offsets.any()
            else {}
        ),
        covariance="HC3" if robust else "classical",
        sse=restore(sse, 2 * response),
        tss=restore(tss, 2 * response),
        residualDf=df,
        rmse=restore(math.sqrt(sse / n), response),
        residualSD=restore(math.sqrt(var), response),
        r2=r2,
        adjustedR2=1 - (1 - r2) * (n - 1) / df if tss else None,
        intervalType="Marginal 95% " + ("asymptotic normal" if robust else "Student t"),
        unit=a.unit,
        rawCondition=raw_condition if math.isfinite(raw_condition) else "infinite",
        scaledCondition=cond,
        rank=rank,
        relativeCutoff=cutoff,
        orthogonality=restore(orthogonality, response),
        qrDifference=restore(disagreement, response),
        influences=int(flags.sum()),
        null=0,
        alternative="two-sided",
    )
