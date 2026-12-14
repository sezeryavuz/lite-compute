# Very small probabilities in rank and contingency tests

## Review historical results

Three older calculations are retired. A saved receipt remains readable.
Open it to see the warning. Choose **Review** to prepare a new recipe,
recheck the design, then preview and run it. Compare the two receipts and
keep the original record. The server refuses a new job, local replay or
imported replay of a retired calculation. API clients can find the former
IDs under `retired` for each method in `GET /api/v1/methods`.

| Retired | Replacement | What to check in older output |
| --- | --- | --- |
| `mann_whitney@1.0.0` | `mann_whitney@1.0.1` | Missing log probability for a large standardized U |
| `signed_rank@1.0.0` | `signed_rank@1.0.1` | Missing log probability for a large standardized signed rank sum |
| `fisher@1.0.0` | `fisher@1.0.1` | Missing log probability or one tail omitted from a two-sided probability |

The revised methods return the natural logarithm `logP` for a probability
below 10⁻⁸. Below the normal binary64 range, `p` is null and `tail`
explains why. A p-value withheld for design or sample size has a separate
reason. Do not convert either case to zero. A two-sided log probability
is already the logarithm of the sum of the two tails.

## A symmetric fixed-margin table

| Group | Event | Other |
| --- | ---: | ---: |
| A | 0 | 525 |
| B | 525 | 0 |

If both margins are fixed, the two endpoint tables are equally probable.
Only these two have the minimum mass. The probability ordered
[two-sided Fisher test](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.fisher_exact.html)
therefore gives `2 / choose(1050,525)`, or a log probability of
−723.40709023796012. On macOS arm64 and Linux arm64 the earlier service
at `184f487` returned −724.100237417873. Both single tails were about
3.36715 × 10⁻³¹⁵. The two-sided call returned one of them. At that magnitude
the relative adjustment used for a floating-point threshold rounds away.
At 600 per arm, even the separate endpoint masses rounded to zero.

For a population of N with S events and a first group of size K, compare
`choose(S,x) × choose(N−S,K−x)` as integers. The denominator is common.
Successive ratios are decreasing, so the tables with strictly greater
mass form one contiguous interval. A binary search on the other side of
the observed count finds the last included boundary, including equality.
If neither neighbour has greater mass the probability is one. Otherwise
use the [hypergeometric CDF and survival function](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.hypergeom.html)
at the two boundaries. For tiny tails sum the included log masses using
[logsumexp](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.logsumexp.html).
The admitted total is at most 100,000. At most 50,001 cell counts are
possible under these margins.

Report the conditional odds and a two-sided conditional interval separately.
The event and the first group define the numerator. A zero diagonal cell
can put the odds at zero. A zero off-diagonal cell can put them at infinity.
Margins must still be positive. Invalid solver outputs, inconsistent limits
and failed root searches stop the calculation. A small p-value need not
imply a precise odds estimate.

## Rank tails

The [rank conventions](ranks.md) are unchanged. For large independent
groups, allocate the pooled average ranks at random without replacement.
The variance of the first rank sum is the product of the group sizes
times the sample variance of the ranks divided by the total size.
Subtracting a constant to obtain U leaves this variance unchanged.
For paired data, remove exact zeros and assign independent random signs
to the remaining average ranks of absolute differences. The variance of
the positive minus negative rank sum is the sum of squared ranks.
These variances include ties. Use no continuity correction.

The ordinary cases use the stated [Mann–Whitney](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.mannwhitneyu.html)
and [signed-rank](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.wilcoxon.html)
procedures. When a two-sided normal approximation falls below 10⁻⁸,
use `log(2) + log Φ(−|z|)` with [log_ndtr](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.log_ndtr.html).
These are still approximations. A log calculation does not make them exact.

## Reproduce the comparison

[The R script](../../tests/science/oracle.R) uses [normal log probabilities](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Normal.html)
and [hypergeometric log masses](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Hypergeometric.html)
on the full support. A separate decimal calculation uses
[alternating bounds for the normal tail](https://dlmf.nist.gov/7.12.E1)
and integer sums for contingency tables. The fourteen [references](../../tests/science/reference.tsv)
include two tied rank cases, a pair of zero differences, an asymmetric
table and a 100,000-observation table. They precede the worker change.
The absolute limit on log probability differences is 10⁻⁶. The
small-table check enumerates event assignments for all positive-margin
tables with two to twelve observations.

Set the [build variables](../maintenance/implementation.md) first. Use a
disposable library for the two-build test. Set `old` to the executable from
`184f487` with its own runtime. Both builds use library format 2.

```sh
python3 -IB tests/science/tiny.py
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/science/ordering.py
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/maintenance/odds_fault.py
python3 tests/contract/rare_events.py "$exe"
python3 tests/contract/rare_upgrade.py "$old" "$exe"
```

These checks cover the named cases. Independent scientific review of the
change and its assumptions is still required.
