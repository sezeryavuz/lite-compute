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
