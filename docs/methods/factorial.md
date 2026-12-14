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

## Where the last solver digits survive

A fit may return the same slopes and intercept on two machines but
different values of `qrDifference`. For this design that diagnostic
compares two corrected solutions **before** adding back the mean response
of 10 mV. A small difference there is observable even when both
coefficients round to 10 mV after the addition.

### An exact rounding boundary

Center the response. For slopes 2 and −3 and a small intercept *u*, the
exact residuals are +1 − *u* and −1 − *u*. The exact score vector is
(−120000 *u*, 0, 0). In binary64 the step from either unit value toward
zero has size 2⁻⁵³. For |*u*| ≤ 2⁻⁵⁴ both residuals round back to +1 and
−1, including the halfway case by the even-significand rule. After that
rounding even an exact summation of the products gives three zeros.
Immediately above the boundary, one sign changes by one step and the other
does not. The [rational checks](../../tests/science/refinement.py) cover
both signs, the midpoint and its immediate neighbors.

### Observations with both solvers

The [standalone test](../../tests/maintenance/solver_trace.py) records the
three coefficients from GELSD and QR at entry to and return from residual
correction. It checks the full design, all 120,000 fitted values, residuals,
leverages, influence flags and Cook's distances, and the independent R
and algebraic targets. These observations used `c17a3a7` with the locked
runtimes. Values below are in mV. The centered intercepts are the only
components that differed after correction.

| Runtime | Corrected GELSD intercept | Corrected QR intercept | Maximum absolute discrepancy |
| --- | ---: | ---: | ---: |
| Native macOS arm64, three runs | −1.986159651096182e−17 | 2.858561078972311e−19 | 2.014745261885905e−17 |
| Linux arm64 guest, OpenBLAS | −4.477975118423681e−28 | 4.050655381516422e−18 | 4.050655381964219e−18 |
| Linux amd64 under QEMU, two library targets | −1.850261789929001e−33 | 3.255014963930512e−19 | 3.2550149639305303e−19 |

Each pair is within the midpoint interval. In all three cases the two
slopes became exactly 2 and −3, and both intercepts became 10 after
restoring the mean. The later harness at `93087ec` read both library target names in the
arm64 guest as NeoverseN1. The case-sensitive prototype had printed
“unclassified”. The arm64 discrepancies match [both sides of the
earlier transfer](../evidence/exchange-796909d.json).

In a separate, disposable Linux container the test used the same
`linux-amd64` dependency lock under [QEMU user emulation](https://www.qemu.org/docs/master/user/main.html)
11.1.4, CPU model `max`. Both libraries reported Katmai by default.
Requesting Haswell changed the initial QR slope for x from
2.0000000000008353 to 1.9999999999983795. Requesting Zen also reported
Haswell and returned the same trace as the Haswell request. These are
two observed targets. Both reproduced the smaller of the two earlier
[amd64 differences](../evidence/exchange.md#two-results-on-linux-amd64).
This emulation lacked AVX-512 and provides no evidence of the specific
library chosen on either historical runner. A direct launch without an
interpreter on the arm64 guest failed with an executable format error.

### Repeat the check

Run from a [prepared checkout](../maintenance/implementation.md).
The second command uses the installed numerical interpreter. It processes
only the synthetic array defined in the test.

```sh
python3 -IB tests/science/refinement.py
"build/$target/python/bin/python3" -IB tests/maintenance/solver_trace.py
```

The test at `93087ec` uses the [OpenBLAS diagnostic settings](https://www.openmathlib.org/OpenBLAS/docs/runtime_variables/)
in a dedicated process. It reports only recognized library target names.
A compatible Linux amd64 host may also exercise Haswell and SkylakeX.
Check the **reported** names alongside each requested target. The two
libraries can select different implementations or ignore a request.
Processors without a complete set of flags receive no corresponding
override. These controls are absent from the analysis interface.

Keep the original diagnostic and both results. The example illustrates
rounding in this orthogonal design. It does not justify discarding
discrepancies, changing the correction count, or relaxing the checks for
other models.

### Changing only the library target on a native runner

Two standard Linux amd64 jobs at `c98e63b` repeated the same synthetic
calculation with a second kernel in the same job. Both OpenBLAS
libraries reported SkylakeX automatically. Both reported Haswell in
the second process. A third job reported Haswell without an override.
The [five observations](../evidence/solver-c98e63b.json) include the
initial values for both solvers.

| Reported target | Corrected GELSD intercept (mV) | Corrected QR intercept (mV) | Difference (mV) |
| --- | ---: | ---: | ---: |
| SkylakeX | −1.992589619923539e−33 | −1.5986507754322768e−17 | 1.5986507754322764e−17 |
| Haswell | −1.850261789929001e−33 | 3.255014963930512e−19 | 3.2550149639305303e−19 |

Both [push](https://github.com/sezeryavuz/lite-compute/actions/runs/49218440902/job/151414231911)
and [draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49218443902/job/151414240210)
reproduced the two earlier diagnostic values exactly. The
[draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49218461166/job/151414295564)
reproduced the smaller value. Both centered intercepts remained within
the interval above in all five trials. All final coefficients and R²
agreed with the algebraic solution.

This experiment shows that changing the library target alone was
sufficient here. Quality checks and API tests ran on separate hosts.
The earlier client runs did not record kernel names. They cannot be
assigned a kernel from their instruction flags or results alone.
[Two distinct core digests](../evidence/exchange.md#checking-the-two-amd64-clients)
remain a failure of bitwise identity. Neither core is a numerical oracle.

## Inspect the reported library targets

For a new Linux statistical result, look under **Analysis population** or
open **Digests and environment**. The worker runs with the [OpenBLAS
diagnostic option](https://www.openmathlib.org/OpenBLAS/docs/runtime_variables/)
during that calculation. The service never requests a specific kernel.
It keeps only two recognized names for the processor family, in the order
reported. It cannot determine from that order which library made each
choice. The names describe a library implementation. They do not identify
the physical processor or prove the cause of a numerical difference.

An empty list in `blasTargets` means the observer could not confirm a
pair. Extra text, an unknown name or an incomplete report clears the
pair. No diagnostic text is copied into the result or forwarded to a log.
Exact runs, Apple silicon builds using Accelerate and older results
do not have this field. An absent field cannot establish a target.

Review the original reference and [repeat the calculation](../api.md#verify-locally-or-transfer).
For identical inputs, compare the two environment checksums,
coefficient estimates, `qrDifference` and diagnostic rows. A changed
environment appears in the result even on exact agreement. A report
within tolerance keeps the original discrepancies. Check the first failed
field before using any result marked different.

Three [Linux client runs](../evidence/exchange.md#observed-library-targets-in-the-same-calculation)
at one source tree captured both library reports during each actual fit.
The small solver difference tracked those reports. The scientific
acceptance test compares full numerical results. Keep the separate
failure of bitwise identity when evaluating a disputed receipt.
