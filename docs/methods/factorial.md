# Balanced design diagnostic comparison

A local transfer from macOS arm64 to a Linux arm64 guest at revision
`7508f4c978caf0ce079961961915d894b01b9878` produced [this failed
report](../evidence/exchange-7508f4c.json). The line matched exactly. The
two Welch probabilities agreed to the declared tolerance. The multiple
regression coefficients also met the numerical threshold, but 60,000
normal quantile positions differed, as did the infinity norms of the
stationarity residual and of the QR versus SVD coefficient difference.
Both the estimates and the individual diagnostics must pass. Keep
`linear@1.0.0` and the shared solver in `hc3@1.0.0` unavailable. The
original result can be read. Never substitute a different solver during replay.

The factorial design has only two mathematical residuals. A stable sort
of slightly unequal floating residuals assigned different positions to
observations that should tie. Small projection errors can also accumulate
over the 120,000 terms of a stationary gradient. An independent reviewer
should check both effects before approving any release.

## Fixed regression criteria

The reference in [factorial_diagnostics.py](../../tests/science/factorial_diagnostics.py)
uses the input ordinal to reconstruct the two factors and error sign.
It imports no solver or production code. Each diagonal of the projection is
3/n. With SSE = n, three terms and n − 3 degrees of freedom, each Cook
distance equals 1/(n − 3). No record passes either influence threshold.
For the Q–Q display order all negative residuals first, then all positive
residuals. Within an exact tie keep the original ordinal. Take the normal
quantile at (zero-based rank + 0.5)/n using the Python standard library
in the independent check. Verify all 120,000 rows, each fitted value
and residual, orthogonality against zero and solver difference against
zero. Use the unchanged [numerical limits](verification.md). Preserve
the original scale, final-row and reference checks.

The candidate 1.0.1 implementation must pass the existing independent
QR and SVD check before any correction. For scaled condition number
at most ε^(−1/4), use two fixed residual corrections with compensated
sums and the triangular QR factors. No fitted value rounding or residual
binning. Retest agreement against the original bound and stationarity
after correction. Reject nonfinite results. The remaining condition,
rank and uncertainty rules stay unchanged. A new build must repeat
the independent R and certified checks and the complete transfer.
Independent review remains open.

## Verifying underflow during an upgrade

The balanced design has XᵀX = 120,000 I and residual sum of squares
120,000. Set ν = 119,997. Each standard error is 1/√ν. For a coefficient
b in (10, 2, −3), the two-sided Student probability is
I_z(ν/2, 1/2), where z = 1/(1+b²). All three probabilities are too
small for a positive binary64 result. Compare their natural logarithms
directly with absolute error at most 10⁻⁶.

[The R calculation](../../tests/science/factorial_tails.R) uses `pt`
with the upper tail and log output. A [separate check](../../tests/science/factorial_tails.py)
expands (1−x)⁻¹ᐟ² on [0,z] in positive terms. Successive integrated
terms have ratio less than z, at most 1/5. For ν = 2m+1, the normalizing
beta integral is π × choose(2m,m)/4ᵐ. The two references agree to
10⁻⁹ on the log scale. Two offline Linux arm64 R 4.6.2 runs produced
the [same six columns](../../tests/science/factorial_tails.tsv) of
coefficient, standard error, t statistic, log probability and both
interval endpoints. Recompute from a checkout with the pinned image
already available.

```sh
sh tests/science/reference.sh factorial | cmp - tests/science/factorial_tails.tsv
python3 -IB tests/science/factorial_tails.py
```

In the [macOS upgrade](../evidence/performance.md#coefficient-labels-during-recovery)
from `3f9a751` to `8463f08`, `linear@1.0.2` reported “Below binary64
resolution”. A new `linear@1.0.3` fit reported “Below normal binary64
range”. Both returned null for p and a finite log probability. The
largest absolute difference from the R log values was 1.22 × 10⁻⁸ or
less. The migration check requires those three specific label changes
and exact agreement on every other estimate field, plus an unchanged
diagnostic digest. This applies to this design on the same machine.
The [small-probability regression cases](log-tests.md) explain why
other fits must be checked independently.
