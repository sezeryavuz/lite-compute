"""Independent rational line fits from pairwise differences of synthetic readings."""

# SPDX-License-Identifier: Apache-2.0
import hashlib
import json
from fractions import Fraction as Q
from itertools import combinations

step = 1_000_000
edge = 999_999_999_999_999


def inputs():
    # Integer millionths. Write the expected rate units explicitly.
    x = [0, 0, 0, step, 2 * step]
    y = [k * step for k in (-1, 0, 1, 2, 5, 4)]
    yield "at threshold", [*x, 3 * step], y, "s", "m", "m/s"
    yield "above threshold", [*x, 3 * step + 1], y, "s", "m", "m/s"
    for width in (10, 11):
        yield f"span {width}", [edge - width, edge - 3, edge], [-edge, 0, edge], "s^2", "m", "m/s^2"
    yield "steep", [0, 1, 1], [-edge, edge, edge], "m", "m", "1"
    yield "tiny", [-edge, -edge, edge, edge], [0, 0, 1, 1], "mg/L", "m", "m/(mg/L)"
    yield "flat", [-edge, 0, edge], [1, -2, 1], "1", "mV", "mV"
    yield "constant", [2, 4, 15], [step * 300] * 3, "s", "K", "deltaK/s"
    yield "negative", [-edge, 0, edge], [edge, 0, -edge], "kg*m", "mg/L", "mg/L/(kg*m)"
    yield "asymmetric", [-edge, 17, edge - 89], [5, edge - 1, edge - 8], "s", "m", "m/s"


def ratio(value):
    return f"{value.numerator}/{value.denominator}"


def display(value):
    rounded = round(step * value)
    before, after = divmod(abs(rounded), step)
    return f"{'-' if rounded < 0 else ''}{before}.{after:06d}"


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode("ascii")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def one(xs, ys, response, slope_unit):
    n = len(xs)
    points = [(Q(x, step), Q(y, step)) for x, y in zip(xs, ys, strict=True)]
    pairs = [(a - c, b - d) for (a, b), (c, d) in combinations(points, 2)]
    xx = sum(x * x for x, _ in pairs)
    xy = sum(x * y for x, y in pairs)
    yy = sum(y * y for _, y in pairs)
    slope = xy / xx
    intercept = sum(y - slope * x for x, y in points) / n
    residuals = [y - (slope * x + intercept) for x, y in points]
    assert sum(residuals) == sum(p[0] * r for p, r in zip(points, residuals, strict=True)) == 0
    sse = sum(r * r for r in residuals)
    r2 = ratio(xy**2 / (xx * yy)) if yy else None
    assert yy - n * sse == xy**2 / xx
    core = dict(n=n, intercept=ratio(intercept), slope=ratio(slope), r2=r2, sse=ratio(sse))
    metrics = dict(
        **core,
        mean=ratio(Q(sum(ys), n * step)),
        meanX=ratio(Q(sum(xs), n * step)),
        sxx=ratio(xx / n),
        sxy=ratio(xy / n),
        syy=ratio(yy / n),
        min=ratio(Q(min(ys), step)),
        max=ratio(Q(max(ys), step)),
        xRange=[ratio(Q(v, step)) for v in (min(xs), max(xs))],
        unit=response,
        missing=0,
    )
    if response != "K":
        metrics["sum"] = ratio(Q(sum(ys), step))
    warnings = ["SMALL_N"]
    if not yy:
        warnings.append("CONSTANT_RESPONSE_R2_UNDEFINED")
    if not sse:
        warnings.append("PERFECT_FIT")
    if min(xs) * max(xs) > 0:
        warnings.append("INTERCEPT_EXTRAPOLATION")
    if max(xs) - min(xs) <= 10:
        warnings.append("NARROW_RANGE")
    for key, value, unit in (("slope", slope, slope_unit), ("intercept", intercept, response)):
        metrics[key] = dict(value=ratio(value), display=display(value), unit=unit)
        if value and not round(value * step):
            warnings.append("ROUNDED_TO_ZERO")
    diagnostics = []
    for i, ((x, y), r) in enumerate(zip(points, residuals, strict=True), 1):
        leverage = sum((x - other) ** 2 for other, _ in points) / xx
        diagnostics.append(
            dict(
                record=i,
                x=ratio(x),
                y=ratio(y),
                fitted=ratio(y - r),
                residual=ratio(r),
                leverage=ratio(leverage),
                influential=n * leverage > 4,
            )
        )
    assert sum(Q(record["leverage"]) for record in diagnostics) == 2
    return dict(core=digest(encode(core)), metrics=metrics, warnings=warnings, diagnostics=diagnostics)


def answers():
    results = {}
    for name, xs, ys, ux, uy, coefficient in inputs():
        sample = one(xs, ys, uy, coefficient)
        sample["metrics"]["xUnit"] = ux
        rows = list(zip(xs, ys, strict=True))
        body = "time,distance\n" + "".join(
            f"{display(Q(x, step))},{display(Q(y, step))}\n" for x, y in rows
        )
        sample["source"] = body
        sample["typed"] = digest(encode([[str(x), str(y)] for x, y in rows]))
        sample["mask"] = digest(encode(list(range(1, len(rows) + 1))))
        sample["detail"] = digest(b"".join(encode(r) + b"\n" for r in sample["diagnostics"]))
        results[name] = sample
    assert len(results) == 10
    at = results["at threshold"]["diagnostics"][-1]
    assert at["leverage"] == "2/3" and not at["influential"]
    assert results["above threshold"]["diagnostics"][-1]["influential"]
    assert results["steep"]["metrics"]["slope"]["value"] == f"{2 * edge}/1"
    assert results["tiny"]["warnings"].count("ROUNDED_TO_ZERO") == 2
    assert results["flat"]["metrics"]["r2"] == "0/1"
    assert results["constant"]["metrics"]["r2"] is None
    assert digest(encode(results)) == "d512494b0cb879225cdcd4283d9b2e14df26c1a8dc3b49d5adca2288008056e3"
    return results


if __name__ == "__main__":
    print(digest(encode(answers())))
