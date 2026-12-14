# Independent comparisons

Freeze references before testing a kernel. Acceptance for real numbers is absolute error
≤ 1e-12 + 1e-10 |reference|, including interval endpoints and residuals. For p below
1e-8 compare log tails with absolute tolerance 1e-6. Never equate underflow to zero.
Exact strings, membership, definedness, warnings and identities require equality.
The exceptions in [strd.json](../../tests/science/strd.json) cover NumAcc4 mean and
SD, Longley coefficients (multiply coefRel by max(1, |reference|)) and AtmWtAg F.
Use all six Longley regressors with an intercept. Read the response first for both
regression files. Fetch original data separately from [NIST](https://www.itl.nist.gov/div898/strd/).
We distribute numerical targets and file hashes only. Check current reuse rights
before sharing any inputs. No NIST endorsement is implied.

Run `python3 tests/science/independent.py` and compare the committed R output using
`tests/science/reference.sh`. The R build uses OpenBLAS on Linux arm64, potentially
sharing low-level routines with SciPy. Use orthogonality as an additional check.
For the eight evenly repeated factorial triples the design Gram matrix is 120000 I
and each residual is ±1, orthogonal to each design column. SSE is 120000 and
total SS is 1680000. Each slope has SE 1/√119997. An eight-unit increase in the
last response adds 8/120000 to all three estimates. These are deterministic software
tests. The generated residuals supply no independent experimental evidence.

For the assay, compute arm means 13 and 11, sample variances 2 and 1. Thus the
contrast has variance 5/6 and Satterthwaite df 5. The pooled alternative uses 14/15.
A failed reference stays visible and blocks clearance until independently resolved.
An independent scientist must still reproduce and sign the evidence.

For changes of measurement scale and large cancellations, check
[mean contrasts, ANOVA and Pearson correlations](centering.md) and
[regression and HC3 unit checks](regression-units.md). Keep
same-sign collisions and unintended rank ties in the rejection suite.

For probability checks, use the [direct log comparisons](log-tests.md) and
the [rank and contingency references](small-probabilities.md) including
the explicit recalculation tests on earlier receipts.

See [profiles and denominators](population.md) for missingness, counts and independent units.
See [ranks and trimmed means](ranks.md) for ordered outcomes, ties and exact test size limits.

See the [independent reference environments](secondary.md) for HC3, trimmed means and conditional odds, and [distributions](distributions.md) for [extreme Student cutoffs](distributions.md#extreme-student-cutoffs), small tails and exact [integer cutoffs](distributions.md#integer-cutoffs).

## Grouped calculations

Use **Prepare table → Summarise by group** to make a new table. Keep up
to four keys. Add a present count and a missing count for each measure.
Keys containing a missing value remain visible. Duplicate keys define
the members of a group. The history records the missing key count,
per-measure omissions, undefined outputs and the first input order.
Each result links to a digest of all contributing ordinal positions,
including positions with an unavailable measurement. Available-case
reductions can therefore have different denominators in the same group.

Use **Quantiles, median and spread** for a descriptive analysis with
quartile fences and the original data points. Quantiles use linear
interpolation between adjacent sorted values, at zero-based position
(n − 1) × p. MAD is the median absolute deviation from the median with
no consistency adjustment. For 0.1, 0.2, 0.4 and 0.8 the median is 0.3
and the absolute deviations are 0.2, 0.1, 0.1 and 0.5. The middle pair
gives 0.15. Simply storing this number in the input scale loses a digit.
DuckDB reads the reviewed columns for preparation. The descriptive
path sorts each sample with NumPy. Both use the same [interpolation
before rounding](translation.md#interpolate-before-rounding), including
for raw MAD, IQR and the diagnostic fences. The [three R cases](../../tests/science/oracle.R)
include a two-element median of 0.15.

For each finite binary64 value the denominator is a power of two.
Align the integer numerators to a common power of two within each group.
With scale D, sum of numerators S and sum of their squares Q, compute
the mean S/(nD) and variance (nQ − S²)/(n(n − ddof)D²) before converting
to binary64. By default ddof is 1. Select 0 for a population divisor.
A singleton has no defined sample variance. An empty measurement group
has a count of zero and no defined numerical summary. Overflow and
underflow of a nonzero result stop the computation.

```sh
python3 -IB tests/science/accumulator.py
python3 -B tests/contract/reductions.py ./litecompute
```

The first test compares two orderings, near-constant series, mixed signs,
large scale factors and tiny contributions with explicit centered
fractions. The second checks the public API against R and arithmetic,
including missing cases, zero denominators and order-statistic limits.

## Exact lines at the decimal limits

A point can land exactly on a diagnostic threshold. In millionths,
take six predictor values 0, 0, 0, 1,000,000, 2,000,000 and
3,000,000. The last point has leverage 2/3. It is **not flagged**
because only leverage strictly greater than 4/6 triggers a flag. Changing only
that last value to 3,000,001 moves the leverage above the cutoff.

The [independent calculation](../../tests/science/edge_lines.py)
uses every unordered pair of readings. Divide the sum of products
of predictor and response differences by the sum of squared
predictor differences to obtain the slope. For one point, the
fraction of that denominator attributable to pairs containing the
point gives its leverage. The leverages sum to two. The residuals
sum to zero and their dot product with the predictor is zero.

Ten examples include that threshold, a predictor span of ten and
eleven millionths, a constant response, a flat line with variation,
absolute temperature, compound units, and both signs at the
input limit. In one perfect fit the nonzero slope and intercept
both display as zero at six decimal places. Keep each fraction
and both warnings. The checksum covers the synthetic CSV, units,
predictions, masks, estimates, flags and warnings. It was fixed at
`ff16e89` before comparison with the service.

```sh
python3 -IB tests/science/edge_lines.py
python3 -B tests/contract/consumer.py ./litecompute
```

The second command checks original and typed identities, runs and
exports each study and requests a fresh replay. A temporary
[client](../api.md#compare-two-exact-line-receipts) can compare
the two permitted summaries. Only the full owner-side test has
access to the original rows and all the diagnostic values.
