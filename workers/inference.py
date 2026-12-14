# SPDX-License-Identifier: Apache-2.0
"""Explicit effect directions and denominators for independent units and pairs."""

import math
import sys
from bisect import bisect_left, bisect_right
from decimal import ROUND_HALF_EVEN, Decimal, Inexact, localcontext
from fractions import Fraction
from itertools import combinations, repeat

import centering
import numpy as np
import scaled
import student
from centering import Sample, number, root
from common import need, real, unit
from discrete import quantiles as count_cutoffs
from reductions import origin
from scipy import special, stats
from scipy.stats.contingency import odds_ratio
from tails import log_gamma_tail, log_student_two_sided, log_survival_f, preserve
from tallies import level_text
from units import difference, product, quotient

MIN_NORMAL = sys.float_info.min
LOG_MIN_NORMAL = math.log(MIN_NORMAL)


def probability(out, p, logp=None):
    need(0 <= p <= 1, "PROBABILITY")
    if p < MIN_NORMAL:
        # A subnormal p can be several orders of magnitude less precise
        # than its direct log tail. Never take the log of its rounded value.
        if logp is None or not math.isfinite(logp):
            out.update(p=None, tail="Tail unresolved at this precision")
        else:
            return log_probability(out, logp)
    else:
        out["p"] = p
        if p < 1e-8:
            out["logP"] = math.log(p)
    return out


def log_probability(out, logp):
    """Avoid reporting a subnormal with misleading relative precision."""
    need(math.isfinite(logp) and logp <= 0, "PROBABILITY")
    if logp < LOG_MIN_NORMAL:
        out.update(p=None, logP=logp, tail="Below normal binary64 range")
    else:
        out.update(p=math.exp(logp), logP=logp)
    return out


def pearson_test(out, coefficient, squared, df):
    """Test a nonperfect association without squaring an overflowing statistic."""
    delta = stats.norm.ppf(0.975) / math.sqrt(df - 1)
    if squared >= 1 << 960:
        # z = 1/(1+squared) <= 2^-960. In I_z(df/2,1/2),
        # replacing (1-u)^(-1/2) by 1 changes the log integral by
        # at most -log(1-z)/2. Keep the exact ratio through the log.
        with localcontext() as ctx:
            ctx.prec = 48
            n, d = squared.numerator, squared.denominator
            log_ratio = (Decimal(n) / d).ln()
            leading = float(-df * (Decimal(n + d) / d).ln() / 2)
        log_probability(out, leading - student.shape(df))
        # asinh(x) - log(2x) is bounded above by 1/(4x²) for x>0.
        fisher = math.copysign(float(log_ratio) / 2 + math.log(2), coefficient)
        t2 = squared * df
        if t2 <= int(sys.float_info.max) ** 2:
            out["statistic"] = math.copysign(root(t2), coefficient)
        else:
            out.update(
                statistic=None,
                logAbsStatistic=(float(log_ratio) + math.log(df)) / 2,
                reason="The t statistic exceeds binary64 range. Use the log of its magnitude.",
            )
    else:
        ratio = math.copysign(root(squared), coefficient)
        fisher = math.asinh(ratio)
        t = ratio * math.sqrt(df)
        need(math.isfinite(t), "NUMERICAL_FAILURE")
        out["statistic"] = t
        p = 2 * stats.t.sf(abs(t), df)
        probability(out, p, log_student_two_sided(abs(t), df) if p < MIN_NORMAL else None)
    out.update(
        interval=np.tanh(fisher + np.array([-delta, delta])),
        intervalType="Fisher z, 95%",
        df=df,
        null=0,
        alternative="two-sided",
    )


def centred_ranks(values, constant):
    """Keep the plotted midranks and reduce their centred doubles as integers."""
    n = len(values)
    # |d| <= n - 1. Guard sums and pairwise dot products independently of
    # the vector limit. Widen to Python integers before squaring a sum.
    need(1 < n and n * (n - 1) ** 2 < 1 << 63, "NUMERICAL_FAILURE")
    ranks = stats.rankdata(values, method="average", nan_policy="raise")
    d = (2 * ranks - (n + 1)).astype(np.int64)
    total = int(d @ d)
    need(total > 0, constant, "Ranks need variation in the input.")
    need(int(d.sum()) == 0 and 3 * total <= n * (n * n - 1), "NUMERICAL_FAILURE")
    return ranks, d, total


def rank_association(left, right):
    """Check perfect rank agreement independently of the rounded coefficient."""
    _, x, xx = left
    _, y, yy = right
    cross = int(x @ y)
    total = xx * yy
    square = cross**2
    need(square <= total, "NUMERICAL_FAILURE")
    reverse = cross < 0
    different = int(np.count_nonzero(x != (-y if reverse else y)))
    need((different == 0) == (square == total), "NUMERICAL_FAILURE")
    with localcontext() as ctx:
        ctx.prec = 100
        magnitude = float((Decimal(square) / total).sqrt())
    result = dict(
        estimate=-magnitude if reverse else magnitude,
        orderComparison="reversed" if reverse else "same",
        differentRanks=different,
    )
    if magnitude == 1 and different:
        result["roundedToBoundary"] = True
    return result


def association(a):
    r = a.r
    ids = r["columns"]
    observed = [a.vector(i) for i in ids]
    offsets = [0.0 if a.kind == "spearman" else origin(v) for v in observed]
    if any(offsets):
        a.warnings.append("WORKING_ORIGIN")
    columns = [v - offset if offset else v for v, offset in zip(observed, offsets, strict=True)]
    need(a.n >= 2, "INSUFFICIENT")
    if a.kind == "spearman":
        # Rank once per column on the single common mask. This also fixes
        # every plotted rank to the full population when paging a matrix.
        need(not r.get("inference"), "PERMUTATION_REQUIRED")
        ties = [a.n - len(np.unique(v)) for v in columns]
        reduced = [centred_ranks(v, "CONSTANT") for v in columns]
        columns = [rank[0] for rank in reduced]
    else:
        samples = [Sample(v) for v in columns]
    results = []
    for i, j in combinations(range(len(ids)), 2):
        x, y = columns[i], columns[j]
        out = dict(left=ids[i], right=ids[j], n=a.n, unit="1")
        if a.kind == "spearman":
            out.update(
                ties=[ties[i], ties[j]], rank="average", **rank_association(reduced[i], reduced[j])
            )
            if out.get("roundedToBoundary") and "ROUNDED_CORRELATION" not in a.warnings:
                a.warnings.append("ROUNDED_CORRELATION")
        else:
            left, right = samples[i], samples[j]
            cross = centering.cross_sum(x, y, left, right)
            if a.kind == "covariance":
                out.update(
                    estimate=number(cross / (a.n - 1)),
                    unit=product(difference(unit(a.cols[ids[i]])), difference(unit(a.cols[ids[j]]))),
                    divisor=a.n - 1,
                )
            else:
                coefficient, squared = centering.association(cross, left, right)
                out["estimate"] = coefficient
                if squared is not None and abs(coefficient) == 1:
                    out["roundedToBoundary"] = True
                    if "ROUNDED_CORRELATION" not in a.warnings:
                        a.warnings.append("ROUNDED_CORRELATION")
                if r.get("inference"):
                    need(
                        len(ids) == 2, "FAMILY", "Predeclare a family before multiple inferential tests."
                    )
                    if a.n >= 4 and squared is not None:
                        pearson_test(out, coefficient, squared, a.n - 2)
                    else:
                        out.update(interval=None, reason="At least four nonperfect pairs required.")
        results.append(out)
    plotting = columns if a.kind == "spearman" else observed
    for n, *coords in zip(a.data["_id"], *plotting, strict=True):
        if len(coords) == 2:
            a.point(dict(record=n, x=coords[0], y=coords[1]))
        else:
            a.point(dict(record=n, coordinates=coords))
    a.warnings.append(
        "CHECK_MONOTONICITY_AND_TIES" if a.kind == "spearman" else "CHECK_LINEARITY_AND_OUTLIERS"
    )
    output = dict(
        pairs=results,
        mask="common complete cases",
        variables=ids,
        axisUnits={key: unit(a.cols[key]) for key in ids},
    )
    if any(offsets):
        output["workingOrigins"] = dict(zip(ids, offsets, strict=True))
    return output


def empirical(a, labels, data, paired=False, diagnostics=True):
    """Retain every row and its within-group empirical distribution position."""
    order = a.cols[a.y].get("levels") if a.cols[a.y]["type"] == "ordered" else None
    result = {}
    for label, x in zip(labels, data, strict=True):
        if paired:
            ids = a.data["_id"][::2]
        else:
            ids = [
                i for i, g in zip(a.data["_id"], a.data[a.group], strict=True) if level_text(g) == label
            ]
        unique, counts = np.unique(x, return_counts=True)
        cumulative = counts.cumsum()
        indices = (
            np.arange(len(unique))
            if len(unique) <= 128
            else np.linspace(0, len(unique) - 1, 128, dtype=int)
        )
        result[label] = dict(
            distinct=len(unique),
            shortened=len(indices) < len(unique),
            points=[[float(unique[i]), int(cumulative[i])] for i in indices],
            n=len(x),
        )
        if not diagnostics:
            continue
        positions = stats.rankdata(x, method="max") / len(x)
        for j, (i, value, frac) in enumerate(zip(ids, x, positions, strict=True)):
            row = dict(record=i, group=label, value=float(value), cumulative=float(frac))
            if order:
                row["level"] = order[int(value) - 1]
            if paired:
                row["secondRecord"] = a.data["_id"][2 * j + 1]
            a.point(row)
    out = dict(empirical=result)
    if order:
        out["order"] = order
    return out


def differences(first, second, precision=None):
    # Exact subtraction of admitted decimal strings, even with a large
    # common offset. A signed-rank rule applies to the differences.
    with localcontext() as ctx:
        # A binary64 operand can have digits down to 10^-1074 and
        # magnitude below 10^309. Allow two such spans for a square
        # and carry positions for the bounded number of records.
        ctx.prec = 2800
        if precision is None:
            ctx.traps[Inexact] = True
            # Floats carry the exact value of their stored bits. Integers
            # and fixed-scale columns enter as their original numerals.
            v = [Decimal(x) - Decimal(y) for x, y in zip(first, second, strict=True)]
        else:
            v = [Decimal(str(x)) - Decimal(str(y)) for x, y in zip(first, second, strict=True)]
            q = Decimal(1).scaleb(-precision)
            v = [x.quantize(q, rounding=ROUND_HALF_EVEN) for x in v]
        values = np.array([real(x) for x in v])
        need(
            not any(d and not x for d, x in zip(v, values, strict=True))
            and len(set(v)) == len(set(values))
            # Only signed ranks order the magnitudes. For a t contrast
            # opposite signs distinguish values even when |x| coincides.
            and (precision is None or len(set(map(abs, v))) == len(set(abs(values)))),
            "COLLAPSED_VALUES",
            "Distinct differences or ranked magnitudes merge. Review precision and scale.",
        )
        return values, Sample.differences(v) if precision is None else None


def paired_difference(raw, precision=None):
    return differences(raw[::2], raw[1::2], precision)


def independent_means(a):
    k = a.kind
    r = a.r
    paired = k in ("paired", "signed_rank")
    contrast = None
    out = dict(
        unit=difference(a.unit),
        locationUnit=a.unit,
        alternative="two-sided",
        null=0,
        intervalType="marginal 95%",
    )
    if k == "one":
        need(r["nullUnit"] == a.unit, "UNIT")
        out.update(direction="mean minus reference", reference=r["null"], locationUnit=difference(a.unit))
        delta, contrast = differences(a.data[a.y], repeat(str(r["null"]), a.n))
        data = [delta]
        labels = ["difference"]
    elif paired:
        labels = ["difference"]
        out["locationUnit"] = difference(a.unit)
        need(a.n % 2 == 0)
        # The projection writes exactly two visits in the reviewed order.
        id_key = a.design["unitKey"]
        ids = a.data[id_key]
        need(ids[::2] == ids[1::2], "PAIR_KEY")
        raw = a.data[a.y]
        if k == "signed_rank":
            out.update(precision=r["precision"], rounding="half-even")
        delta, contrast = paired_difference(raw, r["precision"] if k == "signed_rank" else None)
        data = [delta]
        out.update(direction=" minus ".join(r["contrast"]), independentUnits=a.n // 2)
    else:
        labels, data = a.groups()
        need(len(data) == 2, "GROUPS")
        out["direction"] = " minus ".join(labels)
    if k in ("mann_whitney", "signed_rank"):
        need(all(len(z) >= 2 for z in data), "GROUP_SIZE")
        out["groups"] = {label: dict(n=len(values)) for label, values in zip(labels, data, strict=True)}
        out.update(empirical(a, labels, data, paired))
        return ranks(a, data, out)
    out["groups"] = {}
    original = data
    if k == "yuen":
        out.update(empirical(a, labels, original, diagnostics=False))
    offsets = [origin(v) for v in data]
    if any(offsets):
        out["workingOrigins"] = dict(zip(labels, offsets, strict=True))
        a.warnings.append("WORKING_ORIGIN")
        data = [v - datum for v, datum in zip(original, offsets, strict=True)]
    samples = []
    for idx, (label, v) in enumerate(zip(labels, data, strict=True)):
        n = len(v)
        need(n >= 2, "GROUP_SIZE", "At least two observations are required per variance.")
        if contrast is None:
            sample = Sample(v)
        else:
            # Keep the full differences through centering. Rounding each
            # difference for the plot can change a small mean or its sign.
            sample = contrast
            sample.mean -= Fraction(offsets[idx])
        samples.append(sample)
        mean = number(sample.mean)
        var = number(sample.variance)
        out["groups"][label] = dict(
            n=n,
            mean=number(sample.mean + Fraction(offsets[idx])),
            variance=var,
            min=float(min(original[idx])),
            max=float(max(original[idx])),
        )
        if offsets[idx]:
            out["groups"][label]["meanFromOrigin"] = mean
        if n >= 3 and var > 0:
            # Skew is dimensionless. Avoid cubing a value in an
            # arbitrary measurement unit before taking the ratio.
            shift = math.frexp(float(np.max(np.abs(v))))[1]
            out["groups"][label]["skewness"] = stats.skew(np.ldexp(v, -shift), bias=False)
        if max(abs(original[idx])) > 100 * max(abs(float(np.median(original[idx]))), 1e-12):
            a.warnings.append("REVIEW_UNIT_AND_SCALE")
        ordered = np.argsort(v, kind="stable")
        scores = np.empty(n)
        scores[ordered] = stats.norm.ppf((np.arange(n) + 0.5) / n)
        if paired:
            ordinals = a.data["_id"][::2]
        elif k == "one":
            ordinals = a.data["_id"]
        else:
            ordinals = [o for o, g in zip(a.data["_id"], a.data[a.group]) if level_text(g) == label]
        for oid, x, z in zip(ordinals, v, scores):
            a.point(
                dict(
                    record=oid,
                    group=label,
                    value=x + offsets[idx],
                    normalQuantile=z,
                    extreme=bool(var and abs(x - mean) > 3 * math.sqrt(var)),
                )
            )
    locations = [sample.mean + Fraction(offset) for sample, offset in zip(samples, offsets, strict=True)]
    if len(data) == 1:
        sample = samples[0]
        estimate = number(locations[0])
        sd = root(sample.variance)
        se = root(sample.variance / sample.n)
        df = sample.n - 1
        if paired and sd > 0:
            out.update(dz=estimate / sd)
    elif k == "yuen":

        def trimmed(z, offset):
            z = np.sort(z)
            need(len(z) >= 10, "TRIM_SIZE", "The 20% trimmed comparison requires ten per group.")
            g = len(z) // 5
            h = len(z) - 2 * g
            trimmed_mean = Sample(z[g:-g]).mean + Fraction(offset)
            winsor = Sample(np.clip(z, z[g], z[-g - 1]))
            return trimmed_mean, winsor.ss / (h * (h - 1)), h

        mx, vx, nx = trimmed(data[0], offsets[0])
        mb, vb, nb = trimmed(data[1], offsets[1])
        estimate = number(mx - mb)
        out.update(trim=0.2, trimmedMeans=[number(mx), number(mb)], effectiveSizes=[nx, nb])
        se, df, _ = centering.welch(vx, vb, nx, nb)
    else:
        estimate = number(locations[0] - locations[1])
        se, df, sd = centering.two_sample(samples[0], samples[1], k == "student")
        if sd is not None:
            out.update(d=estimate / sd)
    need(math.isfinite(se) and se > 0, "ZERO_SE", "Nonzero finite standard error required.")
    statistic = estimate / se
    bound = se * stats.t.ppf(0.975, df)
    out.update(
        estimate=estimate,
        se=se,
        df=df,
        statistic=statistic,
        interval=[estimate - bound, estimate + bound],
        confidence=0.95,
    )
    a.warnings.append("CHECK_INDEPENDENCE_NORMALITY_INFLUENCE")
    logp = math.log(2) + stats.t.logsf(abs(statistic), df)
    if not math.isfinite(logp) or logp < LOG_MIN_NORMAL:
        logp = log_student_two_sided(float(statistic), float(df))
    return probability(out, 2 * stats.t.sf(abs(statistic), df), logp)


def ranks(a, data, out):
    out.pop("intervalType")
    out.update(unit="1", interval=None, reason="Point estimate only")
    a.warnings.append("DISTRIBUTION_COMPARISON")
    if a.kind == "mann_whitney":
        x, b = data
        n = len(x) + len(b)
        combined = np.r_[x, b]
        ties = n - len(set(combined))
        need(ties < n - 1, "ALL_TIED")
        rank = stats.rankdata(combined)
        u = rank[: len(x)].sum() - len(x) * (len(x) + 1) / 2
        out.update(
            estimate=u / (len(x) * len(b)),
            statistic=u,
            ties=ties,
            null=0.5,
            direction="First group exceeds second, half credit for ties",
        )
        method = "exact" if n <= 24 and not ties else "asymptotic" if min(len(x), len(b)) >= 20 else None
        if method:
            p = stats.mannwhitneyu(
                x, b, alternative="two-sided", use_continuity=False, method=method
            ).pvalue
    else:
        x = data[0]
        v = x[x != 0]
        n = len(v)
        zeros = len(x) - n
        ties = n - len(set(abs(v)))
        need(n >= 2 and ties < n - 1, "ALL_TIED", "Two distinct nonzero magnitudes are required.")
        rank = stats.rankdata(abs(v))
        plus = rank[v > 0].sum()
        minus = rank[v < 0].sum()
        out.update(
            estimate=(plus - minus) / (plus + minus),
            statistic=min(plus, minus),
            positiveRank=plus,
            negativeRank=minus,
            zeros=zeros,
            ties=ties,
            convention="Wilcox",
        )
        method = "exact" if n <= 20 and not (ties or zeros) else "asymptotic" if n >= 20 else None
        if method:
            p = stats.wilcoxon(
                v, zero_method="wilcox", correction=False, alternative="two-sided", method=method
            ).pvalue
    out.update(calculation=method, continuityCorrection=False)
    if method == "asymptotic" and p < 1e-8:
        if a.kind == "mann_whitney":
            # Random allocation without replacement, including average ranks.
            pairs = len(x) * len(b)
            spread = np.var(rank, ddof=1) * pairs / n
            z = abs(u - pairs / 2) / math.sqrt(spread)
        else:
            # Random signs on the nonzero pairs only. Each term has
            # variance rank² in the positive-minus-negative sum.
            z = abs(plus - minus) / math.sqrt(float(rank @ rank))
        return log_probability(out, math.log(2) + special.log_ndtr(-z))
    if method:
        return probability(out, p)
    out.update(
        p=None, reason="Small tied or intermediate sample requires a reviewed permutation procedure."
    )
    return out


def fisher_probability(out, table):
    """Use integer masses for the ordering, then sum both tails with SciPy."""
    x, b, c, d = map(int, table.flat)
    successes = x + c
    failures = b + d
    draws = x + b
    lo = max(0, draws - failures)
    hi = min(successes, draws)

    def weight(k):
        # The denominator choose(total,draws) is the same throughout.
        return math.comb(successes, k) * math.comb(failures, draws - k)

    threshold = weight(x)
    # The masses are unimodal. Only the side across the mode needs a
    # search. Include equality, including mirrored and adjacent modes.
    if x < hi and weight(x + 1) > threshold:
        left = x
        right = x + 1 + bisect_left(range(x + 1, hi + 1), -threshold, key=lambda k: -weight(k))
    elif x > lo and weight(x - 1) > threshold:
        left = lo - 1 + bisect_right(range(lo, x), threshold, key=weight)
        right = x
    else:
        return probability(out, 1.0)
    dist = stats.hypergeom(successes + failures, successes, draws)
    p = dist.cdf(left) + dist.sf(right - 1)
    need(0 <= p <= 1, "PROBABILITY")
    if p < 1e-8:
        support = np.r_[lo : left + 1, right : hi + 1]
        return log_probability(out, special.logsumexp(dist.logpmf(support)))
    return probability(out, p)


def categorical(a, cells, groups, levels, out):
    need(len(groups) >= 2 and len(levels) >= 2, "MARGINS")
    if a.kind == "fisher":
        need(len(groups) == len(levels) == 2 and a.r["event"] in levels, "TABLE_SHAPE")
        groups = a.r["contrast"]
        levels = [a.r["event"], next(y for y in levels if y != a.r["event"])]
    m = np.array([[cells[g, y] for y in levels] for g in groups], dtype=np.int64)
    out.update(
        rows=groups, columns=levels, table=m, unit="1", alternative="two-sided", null="independence"
    )
    if a.kind == "chi_square":
        chi, p, df, ex = stats.chi2_contingency(m, correction=False)
        need(
            np.min(ex) >= 5,
            "EXPECTED_COUNTS",
            "Each expected count must reach five. Consider fixed-margin Fisher for a 2 by 2 table.",
        )
        out.update(
            statistic=chi,
            df=df,
            expected=ex,
            pearsonResiduals=(m - ex) / np.sqrt(ex),
            standardized=(m - ex)
            / np.sqrt(ex * (1 - m.sum(axis=0) / a.n) * (1 - m.sum(axis=1)[:, None] / a.n)),
            cramerV=math.sqrt(chi / (a.n * min(m.shape[0] - 1, m.shape[1] - 1))),
        )
        logp = stats.chi2.logsf(chi, df)
        if not math.isfinite(logp) or logp < LOG_MIN_NORMAL:
            logp = log_gamma_tail(df / 2, chi / 2, True)
        return probability(out, p, logp)
    try:
        fit = odds_ratio(m, kind="conditional")
        ci = fit.confidence_interval(confidence_level=0.95)
    except (ArithmeticError, RuntimeError, ValueError):
        need(False, "NUMERICAL_FAILURE", "The conditional odds calculation did not converge.")
    # Only a structural endpoint of the fixed margins can imply zero or
    # infinity. Failed estimates and bounds must never turn into a boundary.
    low = not m[0, 0] or not m[1, 1]
    high = not m[0, 1] or not m[1, 0]
    if low:
        valid = ci.low == fit.statistic == 0 and 0 < ci.high < math.inf
    elif high:
        valid = 0 < ci.low < math.inf and fit.statistic == ci.high == math.inf
    else:
        valid = 0 < ci.low < fit.statistic < ci.high < math.inf
    need(valid, "NUMERICAL_FAILURE", "Conditional odds or bounds conflict with the table.")
    out.update(
        estimate="infinite" if high else fit.statistic,
        interval=[ci.low, "infinite" if high else ci.high],
        intervalType="Conditional exact odds ratio, 95%",
        ordering="probability",
        event=levels[0],
        reference=levels[1],
        direction=groups[0] + " relative to " + groups[1],
        boundary=bool(not m.all()),
        null=1,
    )
    return fisher_probability(out, m)


def kruskal_ranks(groups):
    """Return tie-corrected H using exact sums of centred doubled ranks."""
    pooled = np.concatenate(groups)
    n = len(pooled)
    _, d, total = centred_ranks(pooled, "ALL_TIED")
    between = Fraction()
    start = 0
    for group in groups:
        end = start + len(group)
        rank_sum = int(d[start:end].sum())
        between += Fraction(rank_sum**2, len(group))
        start = end
    need(0 <= between <= total, "NUMERICAL_FAILURE")
    untied = n * (n * n - 1)
    return float(between * (n - 1) / total), 3 * total / untied, 3 * total < untied


def omnibus(a):
    labels, groups = a.groups()
    k = len(groups)
    ns = np.array(list(map(len, groups)))
    y = a.vector(a.y)
    need(2 <= k <= 20 and min(ns) >= 2, "GROUP_SIZE")
    if a.kind == "kruskal":
        need(np.min(y) < np.max(y), "ALL_TIED")
        need(k >= 3 and min(ns) >= 5, "GROUP_SIZE")
        h, correction, tied = kruskal_ranks(groups)
        p = stats.chi2.sf(h, k - 1)
        if tied:
            a.warnings.append("TIED_RANK_APPROXIMATION")
        a.warnings.append("DISTRIBUTION_COMPARISON")
        logp = stats.chi2.logsf(h, k - 1)
        if not math.isfinite(logp) or logp < LOG_MIN_NORMAL:
            logp = log_gamma_tail((k - 1) / 2, h / 2, True)
        return probability(
            dict(
                **empirical(a, labels, groups),
                locationUnit=a.unit,
                statistic=h,
                alternative="distributions differ",
                df=k - 1,
                unit="1",
                tieCorrection=correction,
                calculation="Pooled midranks with tie correction and a chi-square approximation",
                groups=dict(zip(labels, ns)),
                null="same distributions",
            ),
            p,
            logp,
        )
    need(np.ptp(y) > 0, "ALL_TIED")
    equal = a.kind in ("anova", "tukey")
    allpairs = a.kind in ("tukey", "games_howell")
    if a.kind == "games_howell":
        need(min(ns) >= 6, "GROUP_SIZE", "Games–Howell requires at least six per group.")
    need(not allpairs or k <= 10, "PAIR_LIMIT")
    datum = origin(y)
    if datum:
        a.warnings.append("WORKING_ORIGIN")
        y = y - datum
        groups = [g - datum for g in groups]
    samples = [Sample(g) for g in groups]
    means = [number(g.mean) for g in samples]
    var = [number(g.variance) for g in samples]
    need(min(var) > 0, "ZERO_VARIANCE", "Review constant groups.")
    diagnostics = {}
    for label, n, m, v in zip(labels, ns, means, var):
        half = stats.t.ppf(0.975, n - 1) * math.sqrt(v / n)
        diagnostics[label] = dict(
            n=n, mean=m + datum, variance=v, interval=[datum + (m - half), datum + (m + half)]
        )
        if datum:
            diagnostics[label].update(meanFromOrigin=m, intervalFromOrigin=[m - half, m + half])
    relativeMeans = dict(zip(labels, means, strict=True))
    for i, value, g in zip(a.data["_id"], y, a.data[a.group], strict=True):
        a.point(
            dict(
                record=i,
                value=value + datum,
                group=level_text(g),
                residual=value - relativeMeans[level_text(g)],
            )
        )
    statistic, df, eta = centering.one_way(samples, equal)
    p = stats.f.sf(statistic, k - 1, df)
    out = dict(
        groups=diagnostics,
        df1=k - 1,
        statistic=statistic,
        null="equal means",
        alternative="at least one mean differs",
        unit=a.unit,
        intervalType="Marginal group mean t intervals, 95%",
    )
    if datum:
        out["workingOrigin"] = datum
    out["df2"] = df
    if equal:
        out["etaSquared"] = eta
    if allpairs:
        procedure = stats.tukey_hsd(*groups, equal_var=equal)
        interval = procedure.confidence_interval(confidence_level=0.95)
        comparisons = []
        for i, j in combinations(range(k), 2):
            entry = dict(
                direction=labels[j] + " minus " + labels[i],
                estimate=procedure.statistic[j, i],
                interval=[interval.low[j, i], interval.high[j, i]],
            )
            p_adj = procedure.pvalue[j, i]
            entry["adjustedP"] = p_adj if p_adj > 0 else None
            if not p_adj:
                entry["tail"] = "Below numerical resolution"
            comparisons.append(entry)
        out.update(family="All pairs", simultaneous="95%", pairs=comparisons)
    a.warnings.append("CHECK_INDEPENDENCE_NORMALITY_INFLUENCE")
    logp = stats.f.logsf(statistic, k - 1, df)
    if not math.isfinite(logp) or logp < LOG_MIN_NORMAL:
        logp = log_survival_f(float(statistic), k - 1, float(df))
    return probability(out, p, logp)


def adjusted_tails(values):
    """Return natural logs only where a BH result lies below the normal range."""
    # Normal inputs cannot yield a subnormal candidate: m / rank >= 1.
    # The subnormal values therefore occupy exactly the first len(order)
    # ranks. Traverse from the last of those ranks, keeping the minimum
    # as a rational. This also uses the last rank in each tied block.
    order = sorted((i for i, p in enumerate(values) if p < MIN_NORMAL), key=values.__getitem__)
    boundary = Fraction.from_float(MIN_NORMAL)
    best = boundary
    logs = {}
    for j in range(len(order), 0, -1):
        index = order[j - 1]
        candidate = Fraction.from_float(float(values[index])) * len(values) / j
        best = min(candidate, best)
        if best < boundary:
            logs[index] = math.log(best.numerator) - math.log(best.denominator)
    return logs


def adjust(a):
    r = a.r
    ids = r.get("hypotheses")
    need(
        isinstance(ids, list)
        and 1 <= len(ids) <= 1000
        and all(type(x) is str and x for x in ids)
        and len(set(ids)) == len(ids) == a.n
        and len(r["columns"]) == 1
        and r.get("family"),
        "FAMILY",
    )
    key = r["columns"][0]
    need(unit(a.cols[key]) == "1" and a.n == a.result["counts"]["total"], "FAMILY")
    v = a.vector(key)
    need(
        np.all((0 < v) & (v <= 1)),
        "P_VALUES",
        "Require one resolved unadjusted probability per hypothesis.",
    )
    if a.kind == "bh":
        need(r["dependence"] in ("independent", "positive"), "DEPENDENCE")
        adjusted = stats.false_discovery_control(v, method="bh")
    else:
        order = np.argsort(v, kind="stable")
        adjusted = np.empty_like(v)
        adjusted[order] = np.minimum(1, np.maximum.accumulate(v[order] * np.arange(len(v), 0, -1)))
    result = dict(
        family=r["family"],
        size=len(v),
        ids=ids,
        raw=v,
        adjusted=adjusted,
        criterion="FDR" if a.kind == "bh" else "family-wise error",
        intervals="marginal only",
    )
    if a.kind == "bh" and (logs := adjusted_tails(v)):
        # The two parallel fields use the declared hypothesis order. Never
        # take a logarithm after the adjusted probability has been rounded.
        result.update(
            adjusted=[None if i in logs else p for i, p in enumerate(adjusted)],
            logAdjusted=[logs.get(i) for i in range(a.n)],
            tail="Below normal binary64 range",
        )
        a.warnings.append("LOG_ADJUSTED")
    if "inputKind" in r:
        result["inputKind"] = "ordinary"
    if "marginal" in r:
        lo, hi = r["marginal"]["lower"], r["marginal"]["upper"]
        left, right = a.vector(lo), a.vector(hi)
        need(np.all(left <= right) and unit(a.cols[lo]) == unit(a.cols[hi]), "INTERVAL")
        result["marginal"] = dict(
            level=0.95, unit=unit(a.cols[lo]), source="supplied", bounds=np.column_stack([left, right])
        )
        a.warnings.append("MARGINAL_ONLY")
    return result


def distribution(a):
    r = a.r
    family = r["distribution"]
    op = r["operation"]
    params = r["parameters"]
    x = a.vector(a.y)
    need(op in ("density", "cdf", "survival", "quantile"))
    names = {
        "norm": ["location", "scale"],
        "t": ["df"],
        "chisq": ["df"],
        "f": ["df1", "df2"],
        "binom": ["n", "probability"],
        "pois": ["mean"],
    }
    need(family in names and sorted(params) == sorted(names[family]), "PARAMETERS")
    values = [real(params[key]) for key in names[family]]
    discrete = family in ("binom", "pois")
    if family == "norm":
        need(values[1] > 0, "SCALE")
    elif family == "binom":
        need(0 <= values[1] <= 1 and 1 <= values[0] <= 10**9 and values[0].is_integer(), "PARAMETERS")
    else:
        need(min(values) > 0, "PARAMETERS")
    if op == "quantile":
        need(np.all((x > 0) & (x < 1)) and a.unit == "1", "PROBABILITY")
    elif family in ("chisq", "f", "binom", "pois"):
        need(
            min(x) >= 0
            and (not discrete or np.all(x == np.floor(x)))
            and (family != "binom" or max(x) <= values[0]),
            "SUPPORT",
        )
    if family != "norm":
        need(a.unit == "1", "UNIT")
    dist = {
        "norm": stats.norm,
        "t": stats.t,
        "chisq": stats.chi2,
        "f": stats.f,
        "binom": stats.binom,
        "pois": stats.poisson,
    }[family](*values)
    fn = {"density": "pmf" if discrete else "pdf", "cdf": "cdf", "survival": "sf", "quantile": "ppf"}[op]
    pending = scaled.pending(x, family, fn)
    if np.any(pending):
        y = np.zeros_like(x)
        if not np.all(pending):
            y[~pending] = getattr(dist, fn)(x[~pending])
    elif discrete and op == "quantile":
        y = np.asarray(count_cutoffs(family, values, x), dtype=np.float64)
    elif family == "t" and op == "quantile":
        y = student.cutoffs(dist, values[0], x)
    elif family == "t":
        normal = np.abs(x) < student.WIDE
        y = np.zeros_like(x)
        y[normal] = getattr(dist, fn)(x[normal])
    else:
        y = getattr(dist, fn)(x)
    need(np.isfinite(y).all(), "NONFINITE", "Boundary density or quantile is undefined.")
    if fn == "ppf" and family in ("chisq", "f"):
        need(np.all(y >= 0), "NUMERICAL_FAILURE")
        scaled.verify_cutoffs(y, x, family, values)
    out_unit = (
        r.get("quantileUnit", "1")
        if op == "quantile"
        else quotient("1", difference(a.unit))
        if op == "density" and a.unit != "1"
        else "1"
    )
    for i, v, z, defer in zip(a.data["_id"], x, y, pending, strict=True):
        row = dict(record=i, input=v, value=z)
        if defer:
            scaled.compute(row, family, fn, values)
        elif (
            family == "t"
            and fn != "ppf"
            and (abs(v) >= student.WIDE or fn in ("sf", "cdf") and z < MIN_NORMAL)
        ):
            student.scaled_result(row, fn, values[0])
        else:
            preserve(row, family, fn, values, dist)
        a.point(row)
    return dict(
        distribution=family,
        operation=fn,
        parameters=params,
        unit=out_unit,
        n=a.n,
        values=[p["value"] for p in a.result["diagnostics"]],
        previewLimit=40,
    )
