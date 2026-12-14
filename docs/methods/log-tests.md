# Reading very small test probabilities

## Affected results

The archived methods in this table could lose precision in both the
ordinary two-sided probability and its natural logarithm. For the
one-way tests the affected probability is the upper F tail. Select
**Review** on an existing run, recheck the design and ask for a new
calculation. Replacing an estimator or changing the design needs
scientific justification. No recalculation is automatic.

| Procedure | Retired | Replacement |
| --- | --- | --- |
| Least squares coefficient | `linear@1.0.2` | `linear@1.0.4` |
| HC3 normal approximation | `hc3@1.0.2` | `hc3@1.0.4` |
| Pearson correlation | `pearson@1.0.1` | `pearson@1.0.4` |
| Common-variance ANOVA | `anova@1.0.1` | `anova@1.0.3` |
| Unequal-variance ANOVA | `welch_anova@1.0.1` | `welch_anova@1.0.3` |

For the three association and group tests, 1.0.2 also addressed this tail
issue. That version was superseded after [additional precision checks](centering.md).
For regression through 1.0.3, also check [measurement units](regression-units.md).
For Pearson 1.0.3, check [extreme associations](centering.md#beyond-a-finite-squared-statistic).
A missing decimal p can indicate a tail below the *normal* range even
if a few subnormal digits could still be written. Use the direct log tail.

The change applies to every recipe using these versions. Historical data
and exports retain the original values. A new method version produces
a separate receipt. See [earlier changes](compatibility.md#comparison-notes)
and the [rank and fixed-margin cases](small-probabilities.md).

## Why two equivalent tests disagreed

Repeat the four combinations of x = ±1 and e = ±1,000 exactly
256 times. Set y = 1,793 x + e. With an intercept the fitted slope
is 1,793, every residual is ±1,000 and the residual degrees of freedom
are 1,022. In this example a two-sided t test on the slope and a test
of zero Pearson correlation give the same absolute t, 1.793 √1022.

The resulting probability is less than the smallest positive normal
binary64 value. Only about 315 equal increments separate it from zero.
A calculation that rounds the tail first then takes its logarithm cannot
reliably distinguish adjacent probabilities. The observed error in log p
on `627f800` was about 0.00018 for the slope and 0.00299 for Pearson.
The [acceptance limit](verification.md) is 0.000001.

| Test | Earlier log p | Independent log p |
| --- | ---: | ---: |
| Slope | −738.6874992826 | −738.6873158221 |
| Pearson | −738.6843297078 | −738.6873158221 |
| HC3 with slope 1,200 | −738.2746540671 | −738.2753859478 |
| Common-variance ANOVA | −738.9762401164 | −738.9749305842 |
| Unequal-variance ANOVA | −738.7840801106 | −738.7845640843 |

These display values are rounded. Compare against the full
[reference file](../../tests/science/reference.tsv). A tiny probability
does not establish a large effect or justify a sampling model. These
balanced synthetic inputs check arithmetic only.

## Independent checks

Use the [Student t](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/TDist.html)
and [F](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Fdist.html)
log tails in [R](../../tests/science/oracle.R). A second check evaluates
the [incomplete beta integral](https://dlmf.nist.gov/8.17) in decimal
arithmetic. For the t tests with even degrees of freedom v, integrate
the series of (1 − x)⁻¹ᐟ² against x raised to v/2 − 1 up to
v / (v + t²), and divide by the complete beta integral. For these
examples the upper limit is below 1/4, giving a geometric bound on the
remainder. For two numerator degrees of freedom the F tail has logarithm
−(v/2) log(1 + 2 F / v), where v is the denominator degrees of freedom.
For HC3 every leverage is 2/1024. The robust slope SE is
32,000 / 1,022. Evaluate the two-sided normal approximation with
alternating bounds as in the [rank checks](small-probabilities.md#rank-tails).

The revised versions calculate the log tail directly for these extreme
values. The API returns `p: null`, a finite `logP` and a reason under
`tail`. If the tail cannot be evaluated reliably, the result must say
so and must never claim a zero probability. The primary comparison also
exercises the one-sample, paired, Welch, pooled and trimmed tests at two
sample sizes, chi-square and Kruskal–Wallis.

After [setup](../maintenance/implementation.md) use a separate executable
and runtime from `627f800` for `old`. Both libraries use format 2.

```sh
python3 -IB tests/science/tiny.py
python3 tests/contract/subnormal.py "$exe"
python3 tests/contract/subnormal_upgrade.py "$old" "$exe"
```

The two-build test inspects the archived receipt, refuses an old job and
both replay routes, recalculates under a reviewed recipe, checks that the
archived export is byte-identical and reproduces the replacement. Review
of scientific eligibility and clearance for release remain independent.
