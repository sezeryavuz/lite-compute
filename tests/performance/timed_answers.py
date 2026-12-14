"""Independent numerical and structural checks for the six timed studies."""

# SPDX-License-Identifier: Apache-2.0
import math
from decimal import Decimal as D
from functools import lru_cache
from pathlib import Path

science = Path(__file__).resolve().parents[1] / "science"


@lru_cache(maxsize=2)
def references(study):
    if study == "B":
        rows = (science / "reference.tsv").read_text().splitlines()
        (values,) = [line.split()[1:] for line in rows if line.startswith("welch\t")]
        statistic, df, se, p, lo, hi = map(D, values)
        # Three readings 10,11,12 against four 12,12,13,15 in mg/L.
        return dict(
            estimate=2,
            unit="mg/L",
            locationUnit="mg/L",
            direction="B minus A",
            groups=dict(
                A=dict(n=3, min=10, mean=11, max=12, variance=1, skewness=D(0)),
                B=dict(n=4, min=12, mean=13, max=15, variance=2, skewness=D(2).sqrt()),
            ),
            statistic=statistic,
            se=se,
            df=df,
            p=p,
            confidence=D("0.95"),
            alternative="two-sided",
            interval=[lo, hi],
            intervalType="marginal 95%",
            null=0,
        )
    assert study == "C"
    # The intercept, x and z are orthogonal, each with sum of squares n.
    # The final sign is the disturbance. SSE is n and TSS is 14*n.
    n = 120000
    df = n - 3
    coefs = []
    rows = (science / "factorial_tails.tsv").read_text().splitlines()
    for term, row, slope in zip(["Intercept", "x", "z"], rows, [10, 2, -3], strict=True):
        estimate, se, stat, log, lo, hi = map(D, row.split())
        assert estimate == slope
        coefs.append(
            dict(
                term=term,
                estimate=estimate,
                se=se,
                statistic=stat,
                logP=log,
                p=None,
                interval=[lo, hi],
                tail="Below normal binary64 range",
                unit="mV",
            )
        )
    return dict(
        adjustedR2=1 - D(n - 1) / (14 * df),
        alternative="two-sided",
        coefficients=coefs,
        covariance="classical",
        influences=0,
        intervalType="Marginal 95% Student t",
        null=0,
        orthogonality=D(0),
        qrDifference=D(0),
        r2=D(13) / 14,
        rank=3,
        rawCondition=D(1),
        relativeCutoff=D(n) / 2**52,
        residualDf=df,
        residualSD=(D(n) / df).sqrt(),
        rmse=D(1),
        scaledCondition=D(1),
        sse=D(n),
        tss=D(14 * n),
        unit="mV",
    )


def assess(expected, observed, key=""):
    if type(expected) is dict:
        assert type(observed) is dict and observed.keys() == expected.keys()
        for name, value in expected.items():
            assess(value, observed[name], name)
    elif type(expected) is list:
        assert type(observed) is list and len(observed) == len(expected)
        for x, y in zip(expected, observed, strict=True):
            assess(x, y, key)
    elif type(expected) is D:
        assert type(observed) in (int, float) and math.isfinite(observed)
        tolerance = D("1e-6") if key == "logP" else D("1e-12") + D("1e-10") * abs(expected)
        assert abs(D(observed) - expected) <= tolerance
        if key in ("orthogonality", "qrDifference"):
            assert observed >= 0
        if key == "p":
            assert 0 <= observed <= 1
        if key == "relativeCutoff":
            assert float(expected) == observed
    else:
        assert type(observed) is type(expected) and expected == observed


def check_fields(name, estimates):
    assert name in ("B", "C", "C64")
    assess(references(name[0]), estimates)
