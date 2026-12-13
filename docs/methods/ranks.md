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

**Kruskal–Wallis** compares at least three groups with at least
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
