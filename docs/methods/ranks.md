# Comparing groups with ranks or trimming

Review the sampling key before making a comparison. A specimen may
contribute one independent value or one pair of visits. Repeated runs
on the same specimen do not make independent groups. Treat a change
selected after inspecting results as exploratory.

## Independent groups

For ordered categories, set levels from lowest to highest at import.
The declared reference category affects model contrasts only. Changing
the order changes filters, sort, ranks and the scientific question.
Codes 1, 2, … on the display give the ordering without implying
equal distances. Use nominal categories for unordered labels.

For **Mann–Whitney** choose a first and second group. The effect
estimates P(first > second) + ½P(first = second). For levels
cold, mild, hot and burning, consider codes (1, 3, 3, 4, 4)
versus (1, 1, 2, 2, 3). Crediting half a point per tie gives 20
points over 25 cross-group pairs. Reverse the order and the
effect becomes 5/25. Small tied samples have no reported p-value.
Tie-free groups with up to 24 observations combined get an exact
two-sided p-value. Otherwise each group needs 20 observations
for a tie-corrected normal approximation without continuity correction.

**Kruskal–Wallis** compares three to twenty groups with at least
five observations each. The chi-square approximation uses k − 1
degrees of freedom for k groups. Inspect the tie correction and
the empirical distributions. Both procedures can be sensitive to
differences in shape. A median shift interpretation needs further
assumptions. All-tied comparisons are unavailable.

**Spearman** averages the ranks at ties, then computes the Pearson
correlation of the ranks over one common set of complete rows.
Inspect the scatter of ranks for monotone relationships. No p-value
or confidence interval is supplied. A constant column blocks correlation.

**Yuen** targets a difference of 20% trimmed means for quantitative
responses. It needs ten independent observations per group. For each
group sort all n values and remove floor(n/5) from each end for the
mean. For the variance replace each removed value by the nearest
retained value and use h − 1 as divisor with h the retained count.
Combine the two variances divided by their respective h and use
Satterthwaite degrees of freedom. The two-sided interval applies to
the trimmed contrast. Compare the untrimmed distributions and review
extremes and units before interpreting a difference.

## Paired signed ranks

Choose a subject key and two ordered visit labels. The first value
minus the second gives a signed difference. Use signed ranks only
when a symmetric difference distribution is defensible. Choose the
rounding scale based on measurement precision before calculation.
Decimal differences are rounded to nearest with ties to even. Omit
exact zeros from the ranks, count them and use the average rank of
each tied nonzero magnitude. At least two different nonzero
magnitudes must remain. Rank-biserial correlation is (R+ − R−) /
(R+ + R−). The test statistic is the smaller rank sum.

With no ties or zeros, at most 20 nonzero pairs get an exact
two-sided test. Otherwise at least 20 nonzero pairs are needed for
the normal approximation without continuity correction. An unavailable
p-value remains unavailable. Rank effects are point estimates.

For very small U or signed-rank probabilities, check the
[log probability and method version](small-probabilities.md) before
interpretation.

## Read and reproduce

The graph shows cumulative fraction at or below each value. The
keyboard-accessible table includes counts. Beyond 128 distinct values
the graph and table use 128 ordered positions including endpoints.
The diagnostic file still covers every included observation or pair.
A point on a difference plot identifies both source records.

```sh
python3 -B tests/contract/ordinal.py ./litecompute
python3 -B tests/contract/comparisons.py ./litecompute
```

The [R calculations](../../tests/science/oracle.R) and the independent
[enumeration of all 70 allocations](../../tests/contract/ordinal.py)
provide checks on directions and conventions.

## Plot a correlation matrix

Choose two to sixteen columns. The covariance and Pearson methods
require numeric variables. Spearman also accepts ordered categories.
Start with the missing-data preview. With the common complete-case
choice, a missing third measurement removes the record from **every**
pair, including the first two. Changing the set of variables can
therefore change both the sample and the ranks.

Read the table of unique pairs and choose the horizontal and vertical
variables for a plot. Open **Coordinates in this plot** for the same
record numbers and numbers used in the graphic. Open **Inspect diagnostic
rows** to move to a different position, then change the plotted pair
without refitting. Each page shows up to 40 complete observations.
The coefficient uses all complete observations. Spearman ranks are
computed once on that population, with average ranks for ties.

The diagnostic stream contains one row per used observation.
For two variables it has `x` and `y`. For a matrix, `coordinates`
follow the `variables` order in the estimates. The
[51-record comparison](../../tests/contract/matrix.py) excludes three
different incomplete rows, checks every point against the original
measurement or the [independent R ranks](../../tests/science/oracle.R)
and replays each result. A single prespecified Pearson pair can request
a 95% Fisher interval under the stated sampling assumptions. A matrix
of many pairs is descriptive.

## Nearly equal rank sums

The [rank-sum formula](https://www.itl.nist.gov/div898/software/dataplot/refman1/auxillar/kruskwal.htm)
and [tie correction](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.tiecorrect.html)
give two independent checks for the Kruskal–Wallis calculation.
For a binary response with t high observations in N records,
midranks are an affine transformation of the binary indicator.
Its total sum of squares is t(N−t)/N. H equals N−1 times the
between-group share of that total and the tie factor is
3t(N−t)/(N²−1). With one high observation in an arm of size m,
H reduces to N/m − 1. This is a severe numerical check. A large
sample with a single unusual value does not make the asymptotic
chi-square approximation a dependable basis for inference.

For distinct ranks, assign complementary pairs i and N+1−i to the
same arm. Three equally sized groups of m measurements now have
identical mean ranks and H = 0. Exchange ranks one and two across
arms. Two rank sums move by one and the third stays fixed. This gives
H = 24 / (mN(N+1)). The probability calculations use the exponential
upper tail at two degrees of freedom and its first-order polynomial
multiple at four.

[Analytic targets](../../testdata/rank-balance.json) contain exact
rational statistics and 85-digit decimal probabilities. The checks
apply 1e−12 plus 1e−10 times the absolute unrounded reference.
For probabilities below 1e−8 compare log probabilities within
1e−6. Reproduce with
`python3 -IB tests/science/reference_rank_balance.py | cmp - testdata/rank-balance.json`.
The ordinary multi-group and ordinal checks against
[R](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/kruskal.test.html)
use the [separate R script](../../tests/science/oracle.R).

### Numerical discrepancy in kruskal@1.0.0

At `57c1430` the [seven-case test](../../tests/contract/rank_balance.py)
missed six limits on macOS arm64. The table shows each affected
field. Rounding here is only for display.

| Case | Field | Returned | Analytic reference |
| --- | --- | ---: | ---: |
| adjacent | H | 0 | 1/206166818816 |
| almost | H | 0.0006509887009279421 | 24574/37748735 |
| full | H | 1.9999994583962912 | 2 |
| full | p | 0.3678795407938906 | exp(−1) |
| lone | H | 1.99999999668917 | 2 |
| lone | p | 0.3678794417804356 | exp(−1) |

These examples expose loss of precision when subtracting two large,
almost equal terms in the uncentred formula. Dividing by a small tie
correction can magnify the error. Keep the previous receipt and review
a new calculation before interpreting affected studies. The exact
probability targets check numerical evaluation of a chi-square tail.
They do not validate the approximation for rare events.

### Centred midranks in kruskal@1.0.1

Give every observation its pooled midrank r. Twice the distance
from the pooled mean rank is the integer d = 2r − (N+1). Sum d
within each group to get Dᵢ and let Q be the sum of d² over all
observations. The tie-corrected statistic is

`H = (N−1) × (Σ Dᵢ² / nᵢ) / Q`.

The tie correction is `3Q / (N(N²−1))`. Midranks are integers or
half-integers in the admitted range. The bound N(N−1)² on Q
protects the signed 64-bit reductions. Square each Dᵢ after converting
it to an arbitrary-precision integer. Sum the between-group terms as
rationals and round once for H. If Q is zero, all values are tied and
the test stops. There is no change to the minimum group sizes or to the
approximation for the p-value. A tied sample carries a warning.

The [independent partitions](../../tests/science/rank_partitions.py)
cover all nonconstant binary allocations across groups of five, six
and seven observations and additional examples up to twenty groups.
They use uncentred rational sums and the multiplicities of tie blocks.
The [comparison](../../tests/science/check_ranks.py) checks the original,
reversed and sign-inverted ranks. It also exercises a million entries
in the helper, outside the small service profile.

To inspect the transition, build `57c1430` and the current version in
separate clean directories with their own runtime. From the current
checkout, run the following with the [browser test
dependencies](../../CONTRIBUTING.md) installed. Use only synthetic
libraries. The checks start their own loopback services.

```sh
python3 tests/contract/rank_balance.py "$CURRENT"
python3 tests/contract/rank_balance_upgrade.py "$EARLIER" "$CURRENT"
```

The variables identify the two executables. The transition check
preserves the receipt and original export, refuses a retired replay
and requires explicit review before a new calculation.

## When one rank changes

[R computes the correlation of the ranks](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/cor.html)
with [average ranks for ties](https://stat.ethz.ch/R-manual/R-devel/library/base/html/rank.html).
For a pair with ranks 1 through N in both columns, write S = N(N²−1)/12.
Swapping ranks 1 and 2 in the second column changes ρ from one to
1−1/S. Changing just the first entry from 1 to 2 makes the first two ranks
1.5. The new ρ is √(1−1/(2S)). Reversing the second variable reverses
the sign in each case.

At a million observations both positive values round to 1 in binary64.
The [interpretation of a perfect monotone
relationship](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.spearmanr.html)
depends on the actual order of the records. Test the exact distinction
between aligned and changed ranks separately from the numerical
tolerance of 1e−12 plus 1e−10 times the absolute reference. If an
imperfect pair rounds to either endpoint, the reader needs a visible
warning. The [analytic targets](../../testdata/rank-order.json) retain
the rational square and 85-digit reference for each sample size.
Reconstruct them with
`python3 -IB tests/science/reference_rank_order.py | cmp - testdata/rank-order.json`.

### Earlier endpoint display

On macOS arm64 at `57c1430`, `spearman@1.0.0` returned −1 for the
correct reversal and ±1 for each of five imperfect pairs at N =
1,000,000. All six coefficients met the numerical tolerance. None
carried a rounding warning. The [matrix check](../../tests/contract/rank_order.py)
uses an increasing sequence, its negative, the adjacent swap and
the new tie as its four columns. Here both the swap and the tie affect
the ranks of the first two rows. Looking at the printed coefficient
alone loses that distinction. Keep the earlier export for inspection
and check the full ranks before claiming perfect ordering.

### Read the rank comparison

For `spearman@1.0.1`, **Second ranking** shows how to compare the
pairs of ranks on the complete rows. A nonnegative coefficient keeps
the second ranking as observed. A negative coefficient replaces the
second rank r by N+1−r. **Ranks that differ** counts rows where the
two resulting midranks differ. A change in one cell can move more than
one rank. A swap of the first two ranks changes two rows. Tying those
rows also changes two ranks, from 1 and 2 to 1.5 and 1.5.

Each `estimates.pairs` entry returns `orderComparison` (`same` or
`reversed`) and `differentRanks`. When the magnitude rounds to one
despite differences, `roundedToBoundary` is true and the result lists
`ROUNDED_CORRELATION`. The stored coordinates always show the original
ranks. The choice of orientation only affects the comparison count.

Twice each centred midrank is an integer. Integer dot products give
the signed cross-product and both sums of squares. Exact equality
between the squared cross-product and the product of the two sums
of squares must agree with the direct comparison of the ranks.
A constant series stops the calculation. Compute the square root of
the squared ratio at 100 decimal digits and round to binary64 after
restoring the sign. No population inference follows from these labels.

The [direct checks](../../tests/science/check_rank_order.py) cover
both signs for each perturbation plus ties, zero and a constant.
For an end-to-end check, run one of the following from a checkout
with an installed runtime. The large comparison and the
[two-build check](../../tests/contract/rank_order_upgrade.py) need a
machine suitable for the large profile. The latter also needs the
browser dependencies and an earlier executable from `57c1430`.

```sh
python3 -B tests/contract/rank_order.py "$CURRENT"
python3 -B tests/contract/rank_order.py "$CURRENT" large
python3 -B tests/contract/rank_order_upgrade.py "$EARLIER" "$CURRENT"
```

### Observations on Apple silicon

Using `a987bc1` on macOS arm64, all six pairs replayed exactly at
each vector limit. The table shows 17 significant digits for
the increasing first column. Its reversed counterpart gave the
corresponding negative values.

| Complete rows | Swap | New tie | Warned pairs out of six |
| ---: | ---: | ---: | ---: |
| 150,000 | 0.99999999999999645 | 0.99999999999999911 | 0 |
| 250,000 | 0.99999999999999922 | 0.99999999999999978 | 0 |
| 1,000,000 | 1 | 1 | 5 |

The exact reversal remained −1 with zero differences in each case.
The other five pairs each had two differing ranks. The million-row
upgrade retained the diagnostic digest and original export. After a
keyboard review at 320 CSS pixels the browser identified rounded
values of both signs. The older recipe was ineligible for replay.
Two Kruskal–Wallis upgrades from the same earlier build also preserved
the original exports and replayed the replacement results exactly.

The tested executable SHA-256 was
`9cf31355164524a2b30ace0e8d94b30645ccb061fe78d707ac9ddc87b7143347`.
These checks cover rank calculations, presentation and repeatability.
Independent scientific review remains open.
