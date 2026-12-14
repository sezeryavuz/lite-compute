# Testing a large measurement baseline

Store the following measurements as exact integers. Add the common
datum `2^52` to every response. Each source measurement remains exactly
representable in binary64. The smallest step immediately above the
datum is 1. A mean, median, fitted value or interpolated quartile can
lie between two representable numbers.

* For association use x from 0 through 7 and responses 0, 1, 2, 5,
  2, 5, 7, 8. Translate both columns. Compare covariance, Pearson r,
  two-sided probability and both interval endpoints. Also check
  variance, SD, IQR and unscaled MAD. For the one-sample test use
  a reference of the datum plus exactly 0.5, supplied as decimal text.
* For classical and HC3 regression keep x unshifted. Check the slope,
  SSE, R², slope SE and all eight signed residuals. The centered cross
  product is 46 and the centered predictor sum of squares is 42, so
  the slope is 23/21. The response sum of squares about its mean is
  119/2. Use the independent leverage formula
  `h[i] = 1/8 + (x[i] − 3.5)² / 42`.
* For Welch, pooled t and both one-way tests translate the two groups
  in [the R script](../../tests/science/oracle.R). The requested effect
  is B minus A. Check both means indirectly by their difference, SE,
  statistic, degrees of freedom, probability and the t interval endpoints.
  With two groups each F statistic equals its matching squared t statistic.
* Double the [WRS2 example](../../tests/science/secondary.R) so that
  every input is integral before adding the datum. Its trimmed-mean
  difference and interval endpoints should double. The absolute test
  statistic, probability and degrees of freedom should stay fixed.
* Independently, the dot product of `[2^52, 1, −2^52]` with `[3, 1, 3]`
  equals 1. Each input and each individual product is exactly representable.

## Fixed comparisons

Run `sh tests/science/reference.sh` with the pinned offline R 4.6.2
image and compare every line with [reference.tsv](../../tests/science/reference.tsv).
The `shift` lines use inputs at their original small scale. Do not
add the datum to the R data. The tests depend on translation invariance.
These variations change no measurement difference, grouping or mask.
The WRS2 reference uses [secondary.tsv](../../tests/science/secondary.tsv).

Require the original tolerance of `1e-12 + 1e-10 × abs(reference)`
on each specified finite value. Missing output, a lost observation,
a changed decision about definedness or an unexpected refusal fails
the case. No rounding before comparison. Use the same targets for
reversed row order after matching residuals to their original records.

## First results and follow-up

The first run at `b2c617d` on macOS arm64 failed 11 of 12 cases in
both row orders. See [the executable comparison](../../tests/contract/translation.py).
This table shows a selected quantity per case. For exact comparisons use
the full-precision references above.

| Implementation | Observation | Independent expectation |
| --- | ---: | ---: |
| describe 1.0.0, IQR | 4 | 3.75 |
| covariance 1.0.0 | 6.428571428571428 | 46/7 |
| pearson 1.0.0 | numerical warning and refusal | r near 0.920184 |
| one 1.0.0, difference | 3.75 | 3.25 |
| linear and hc3 1.0.1, SSE | 14 | 383/42 |
| welch and student 1.0.0, difference | 6 | 299/60 |
| welch_anova 1.0.0, F | 2.6877533206198123 | 1.707456016223603 |
| yuen 1.0.0, difference | −2 | −0.6 |
| dot 1.0.0 | 0 | 1 |

The classical F, both degrees of freedom and probability matched in
both orders. Test the ancillary output independently by comparing
group sample variances, classical eta squared and every signed residual
with `shiftWithin` from the translated R fit. Compare the grouped
preparation IQR and MAD with the same `shiftOrder` targets already
used for the descriptive method. The same tolerances apply.

The ancillary checks at `5312ce4` found 25 differences for classical
ANOVA in each order. Both group variances, eta squared and all
22 residuals differed beyond tolerance. The grouped preparation IQR
and MAD were 4 and 2.5 respectively. A check of F alone would have
missed all these errors.

## Reading a result across the change

The following statistical implementations are withdrawn. A saved run
and its receipt remain readable. The methods response reports the older
IDs under `retired`. New jobs and replay require an available implementation.
To investigate, preserve the earlier result, review the new method and
submit a separate calculation. Keep the difference in implementation
visible when comparing the runs.

The table records the original corrections. For subsequent changes see
[centred sums and contrasts](centering.md), [log tests](log-tests.md)
and [mixed ranges](#quartiles-with-distant-observations).

| Procedures | Withdrawn | First correction |
| --- | --- | --- |
| describe, covariance, pearson, one, welch, student, yuen, anova, welch_anova, dot | 1.0.0 | 1.0.1 |
| linear, hc3 | 1.0.1 and the [earlier solver](factorial.md) | 1.0.2 |

Where the numerical span is at most one eighth of the magnitude of
the endpoint nearest zero, shift a same-sign series by that endpoint.
The subtraction is exact in binary64 because the two operands differ
by less than a factor of two. This origin is unchanged when reordering
observations. Other series retain the original working scale.
Center the response and columns for regression and carry out residual,
uncertainty and rank checks before restoring the original location.
For an independent two-arm contrast the origins can differ. Combine
the relative means and both origins with exact fractions. One-sample
and paired tests keep decimal differences through the moment calculation. An inner product accumulates
exact products of the binary inputs with integer numerators and a common
power-of-two denominator. Only the final dot product is rounded.

The `WORKING_ORIGIN` warning calls out shifted calculations. Inspect
the original records and the `relative`, `workingOrigin` or
`workingOrigins` fields under the full-precision estimates. A
displayed fitted value or quartile at the original large location can
still round to the nearest represented value. Use the residual or spread
from the calculation instead of subtracting these rounded locations.
Earlier preparation versions used the same shift before DuckDB
computed the interquartile range or raw MAD. The examples below show
why that could still give the wrong answer.

Run `python3 tests/contract/translation.py ./litecompute` and
`python3 -IB tests/science/accumulator.py`. Independent human review
of these comparisons remains a release requirement.

## Quartiles with distant observations

Let D = 2⁵². Every integer in the following sample is represented
exactly by binary64.

```text
0, D, D, D, D+1, D+1, D+2, D+3
```

With [type 7](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/quantile.html)
quantiles, Q1 is D and Q3 is D + 5/4. The median is D + 1/2.
The [raw MAD](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/mad.html)
uses that median, with constant 1. It is 1/2. The upper fence is D + 25/8.
Only the first record is beyond either fence. Adding one distant
measurement should never change the arithmetic convention for a group.

For `0, D−1, D, D, D, D, D+1, 2D`, both central quartiles round to D.
Their [difference](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/IQR.html)
is 1/2. Both fences coincide with measurements. Exactly two records lie
**strictly** beyond them. A fence is a diagnostic. Keep every observation.

The [reference](../../tests/science/reference_order_statistics.py) uses rational
arithmetic, including for the nine probability positions and all
absolute deviations. It generates [14 groups](../../testdata/order-statistics.json).
Check the original and reversed input, the negative reflection, a
change of scale, both grouped preparation and descriptive analysis.
The narrow-range control also has separate R values in `shiftOrder`.

```sh
python3 -IB tests/science/reference_order_statistics.py | cmp - testdata/order-statistics.json
```

Require the frozen sample membership and outside flags exactly. Compare
all finite answers before display rounding against the original absolute
and relative tolerances. For these binary input fixtures also check the
nearest binary64 representation of each quartile, fence, median, MAD
and IQR. An unexpected refusal fails the check.

### Initial results for mixed ranges

Run `python3 tests/contract/order_statistics.py ./litecompute`. The
[client](../../tests/contract/order_statistics.py) compares the first
40 diagnostic rows to the corresponding export rows. It then checks
all 96 records by ordinal. Decode measurement values as binary64 before
comparison. A shortest decimal spelling without a decimal point can
still represent a floating-point measurement.

Using the `426ee58` targets on macOS arm64 at `cc56008`, **nine of 14
groups** failed on both paths. Each result repeated across int64,
decimal and binary64 sources, in both orders. Here are the counts for
one source and order.

| Check | Descriptive analysis 1.0.1 | Grouped preparation |
| --- | ---: | ---: |
| IQR | 9 | 9 |
| Raw MAD | 4 | 4 |
| Lower and upper fence | 9 each | — |
| Set of records beyond the fences | 8 | — |
| First quartile as a requested quantile | 0 | 2 |

The six trials had 324 discrepancies in total. For the first worked
sample the reported IQR and raw MAD were both 1. The last record was
incorrectly flagged. For the second, IQR was 0 and records 2 and 7
were incorrectly marked outside. Checking a narrow range alone missed
both errors. The nearest-endpoint shift was disabled by the distant
values. Subtracting interpolated locations after rounding and taking
deviations from the rounded median lost information.

### Interpolate before rounding

In `describe@1.0.2` and the `type7@2` grouped calculation, start
from the reviewed binary64 values. Use the [linear quantile
position](https://numpy.org/doc/stable/reference/generated/numpy.quantile.html)
`(n − 1) × p` with zero-based indices in binary64. Interpolate between
its two neighbours using exact ratios. This preserves the precision of
the admitted observations and the fractional part of that computed
position. It cannot restore digits lost before the calculation.

* Subtract the unrounded quartiles to get the IQR. Find the median of
  absolute deviations from the unrounded median. From the centre of
  a sorted group, distances increase to the left and to the right.
  Partition those two sequences at the middle of their merged order
  to find the median without storing a ratio for every observation.
* Compute the two fences before rounding. Compare the observations
  with the lowest representable value on or above the lower fence,
  and the highest on or below the upper fence. Equality stays inside.
  The browser plots the flags saved with the records.
* Read the `relative` table for a compact central range far from zero.
  For the second example its origin is D and the quartile offsets
  are −1/4 and +1/4. The fence offsets are −1 and +1.
  Separate absolute locations may still round together.

The [grouped calculation](../../workers/grouping.py) shares one
packed vector per measure across requests in a group and sorts one
measure at a time. Admission still counts every requested ordered
cell. The [independent boundaries](../../tests/science/order_limits.py)
use evenly spaced integers, repeated values and exact fractions.
Run the following from a checkout with test dependencies installed.

```sh
python3 -IB tests/science/order_limits.py | cmp - testdata/order-limits.json
python3 -IB tests/science/check_order_statistics.py
python3 tests/performance/ordered.py ./litecompute small
python3 tests/contract/order_statistics_upgrade.py "$EARLIER" ./litecompute
```

Set `EARLIER` to a separate, verified executable at `cc56008` with its
own runtime. Use only disposable libraries. Repeat the performance
command with `laptop` or `large` on a machine with sufficient resources.
The first command checks the fixture. The second compares with a
direct sort of all deviations. The service checks include a vector
one record over budget and a set of measures one cell over budget.

### Measurements after the correction

At `9b60b27` on macOS arm64 the original 14 groups agreed on both
paths in each of the three numeric types and both row orders. No
difference remained in the 324 fields or decisions listed above.
All six fresh replays matched exactly, including the diagnostic hashes.
With `cc56008` as the older build, [replacement and
review](../../tests/contract/order_statistics_upgrade.py) preserved
the earlier direct export byte for byte and blocked the retired
replay. A prior grouped table and its sorted descendant stayed
readable. New analyses, a join using the table on the right, all three
exports, an existing download ticket and a restricted receipt stopped.
The mean-only control with a count stayed usable. Both the grouped
notice and the direct replacement were reachable by keyboard at 320 px.

The helper agreed on all 11,439 sorted samples of lengths one through
nine from seven input values. These include ties and sign changes. It
checked 160 fence positions around powers of two. For one million
presorted measurements, the median, IQR and raw MAD used an additional
1,363 bytes at the traced Python allocation peak. This narrow check
excludes the sorted vector itself and the service.

The [service trial](../../tests/performance/ordered.py) used fresh
libraries and the `dc1e617` targets. One observation per profile on
a 16 GiB M1 Pro, with other maintenance work running. CPU seconds sum
the service and child processes. The totals below cover upload,
refusal, selection, description, fresh replay, another upload and
grouped preparation. The client ran outside the sampled process tree.

| Profile | Vector rows | Ordered cells | Seconds | CPU s | Peak RSS, bytes | Peak scratch, bytes | Allocated at end, bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Small | 150,000 | 1,000,000 | 20.492 | 15.337 | 175,505,408 | 24,326,144 | 29,290,496 |
| Laptop | 250,000 | 2,000,000 | 22.895 | 21.830 | 188,874,752 | 49,324,032 | 52,621,312 |
| Large | 1,000,000 | 8,000,000 | 69.034 | 65.259 | 365,789,184 | 213,319,680 | 214,056,960 |

Each selected series matched the expected quartiles, quantiles,
fences and MAD and replayed exactly. One extra record stopped both
paths. Eight ordered columns filled the cell budget. One more present
value in a ninth column stopped preparation. No extra version was
committed, and staging and scratch were empty at the end. The peaks
are sampled and may miss brief activity. These are size checks without
a timing percentile or a hardware certification.
