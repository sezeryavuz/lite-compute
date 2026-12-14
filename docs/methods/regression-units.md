# Regression in very large or small measurement units

For a saved `linear` or `hc3` calculation through 1.0.3, retain the
original export, review the measurements and consider a new analysis
with 1.0.4. In particular, review residual spread, standard errors,
intervals and any claim of an exact fit. Confirm the units, sampling
design and model again. Earlier records remain readable. LiteCompute
cannot silently substitute a newer method for a historical replay.

## Read one coefficient

A slope in metres per second and an intercept in metres need
separate axes. The overview groups coefficients by their unit
label. Numbered terms refer to the same positions in the full table.
Even coefficients with matching units can answer different questions.

Choose **Inspect one interval**, then select the coefficient by
name or number. The browser reads the saved estimate, endpoints and
standard error without making a request. The detail plot expands to
the two limits and marks zero with a dashed line if it falls inside
the interval. Compare the numbers when switching terms. The apparent
width stays the same by design. If both limits rounded to the same
stored value, inspect the numbers and review the scale. When the
variance is unresolved, the view gives the reason for withholding
the interval.

In the Factorial example, the coefficient for x is 2 mV per unit of x
at fixed z. Its marginal 95% Student interval is about 1.99434 to
2.00566 mV. Switch to z to see an interval entirely below zero.
These intervals cover individual coefficients. They give no joint
95% guarantee and the picture alone cannot establish causation.

The [R reference](../../tests/science/factorial_tails.R) uses
119,997 residual degrees of freedom and a standard error of
1/√119997 for each term. The [independent check](../../tests/science/factorial_tails.py)
uses each half-width h to evaluate the central Student probability
as the regularized incomplete beta function at h²/(1+h²), with
parameters 1/2 and 119997/2. At both ends of every frozen interval
this probability agrees with 0.95 to within 10⁻¹². Increasing
each width by one part in a thousand breaks that check. The browser
contract compares the displayed numbers to the full R values.

## A calculation with known answers

At each of two predictor levels, −1 and 1 second, use four independent
synthetic measurements. At the first level take −2, 0, −2, 0 metres.
At the second take 4, 6, 4, 6 metres. The group means are −1 and 5.
The intercept is 2 m and the slope 3 m/s. The residuals alternate
between −1 and 1 m. SSE is 8 m² and total sum of squares is 80 m².
The fit gives R² = 0.9, adjusted R² = 53/60 and six residual degrees
of freedom. Each leverage is 1/4 and every Cook's distance is 1/6.

The columns are orthogonal and have squared lengths of eight.
Ordinary coefficient variance is (8/6)/8 = 1/6 in each coefficient's
squared unit. HC3 divides the squared residuals by (1 − 1/4)², giving
coefficient variance 2/9. The independent [R calculation](../../tests/science/fit_scales.R)
fits eight more models, each with one observation removed. For each
coefficient the sum of the eight squared changes from the full fit
checks HC3 without using the production covariance formula.
The ordinary intervals use a Student critical value with six degrees
of freedom. HC3 uses a normal critical value.

## Where scaling matters

Multiply x by 2^u and y by 2^v. The slope and its SE and interval
endpoints must change by 2^(v−u). The intercept, its uncertainty,
fitted values, residuals and residual SD change by 2^v. Both sums of
squares change by 2^(2v). R², leverage, Cook's distance and the test of
a zero coefficient are unchanged. The examples check these relations
in base units so a small absolute error cannot hide lost digits.

With v = −530, 1.0.3 reported a residual SD equivalent to
1.1546917286796723 m on macOS. The target is √(4/3), approximately
1.1547005383792515 m. On a perfect line with v = −538 the earlier
total sum of squares scaled back to 64 m² instead of 72 m². Each
squared deviation rounded before summation. At u = −600 a genuinely
varying predictor could appear constant when its variance rounded to
zero. For very large measurements an intermediate product could
overflow even when the final standard error was representable.

## Calculation and limits in 1.0.4

After constructing model terms, the solver inspects the maximum absolute
value in each column and the response. For a nonzero maximum with base-two
exponent outside [−200, 200], it divides the column by the corresponding
power of two. This leaves room for squared terms and covariance products.
Every input must survive an exact round trip. Centering and standardization
still precede the QR and SVD checks. The coefficient tests use working
units. The response and predictor exponents determine how to convert
each reported coefficient, standard error, interval and diagnostic
back. The browser shows **Scale factors** when this happens. The estimate
record stores `workingExponents` and the warnings include `BINARY_RESCALE`.

Changing units does not cure a dependent design. A squared term or
interaction outside the supported arithmetic range can still fail before
fitting. A result that overflows, turns a nonzero value into zero or loses
more than 10⁻¹¹ of its magnitude on the return conversion fails with
`NUMERICAL_FAILURE`. Review the units and use a documented conversion
on a new version if scientifically appropriate. A truly constant response
has no defined R². An exact or unresolved residual variance still
withholds inference.

## Repeat the comparison

The [reference calculation](../../tests/science/fit_scales.py) and
[R values](../../tests/science/fit_scales.tsv) were fixed at `8e9966a`.
Two runs of R 4.6.2 in the pinned Linux arm64 container produced SHA-256
`0e54ec5faaec83f4d8c52164c1c98a5867b93ea90d4ce43791e7844845141856`.
Numerical libraries can overlap. The group means, variances and projection
identities above are independent of the matrix libraries. Apply the
[unchanged tolerances](verification.md) after expressing each quantity in
base units. The test also checks log tails, both interval limits, each
diagnostic record and withheld inference in perfect and constant cases.

After obtaining the reviewed R image and local runtime, run from the
repository root.

```sh
sh tests/science/reference.sh fit-scales | cmp - tests/science/fit_scales.tsv
python3 -IB tests/science/fit_scales.py
python3 -B tests/contract/regression_scale.py ./litecompute
```

On `a20f77f`, the [REST client](../../tests/contract/regression_scale.py)
from `9065a86` found the following exceptions among the 66 comparisons.
The import declares a reviewed conversion to binary64. These counts
include an expected refusal with the wrong error class. They do not
estimate prevalence among scientific studies.

| Old build | Different or missing value in a completed fit | Refusal of an expected fit | Incorrect reason for refusal | Total |
| --- | ---: | ---: | ---: | ---: |
| Native macOS arm64 | 8 | 26 | 4 | 38 |
| Linux arm64 container | 7 | 27 | 2 | 36 |

At `796909d`, all 66 checks agreed on native macOS arm64 and in a
disconnected Linux arm64 container. The checks exercised noisy, exact
and constant responses and the expected numerical refusals. Both builds
also refused four unrepresentable products before fitting. The
condition, leverage and rank thresholds and 64 successful REST responses
passed their separate checks on both systems.

The [upgrade check](../../tests/contract/regression_upgrade.py) starts the
two executables in sequence. It compares retained exports, checks refusal
of both replay routes for an obsolete method and tests a reviewed replacement
on the same immutable input. To repeat, use an isolated environment with
the browser test dependencies and separate runtime directories.

```sh
python3 -B tests/contract/regression_upgrade.py "$previous" "$current"
```

With the macOS executables from `a20f77f` and `796909d`, both original
runs retained their exports. Both replacement runs replayed exactly in
a fresh calculation. At a width of 320 CSS pixels the keyboard journey
reached the earlier evidence and the new scale factors for both methods.

The [solver checks](../../tests/maintenance/solver_fault.py) also exercise
2,098 power-of-two inputs and reject irreversible conversions. The release
decision still needs independent replication and expert review.
