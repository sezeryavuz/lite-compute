# Procedures on hold

The following comparisons failed the predeclared rule of 1e-12 absolute
plus 1e-10 relative error on macOS arm64. The reference is R 4.6.2
on Linux arm64. See [reference.tsv](../../tests/science/reference.tsv)
and [the independent R script](../../tests/science/oracle.R).

| Quantity | R | SciPy 1.18.0 |
| --- | ---: | ---: |
| Tukey B minus A, lower simultaneous endpoint | 0.042650050304030351 | 0.042650022993711456 |
| Games–Howell C minus A, adjusted probability | 0.000041853078307618752 | 0.00004185327387695725 |

Run the bundled Python interpreter on `tests/science/posthoc.py` to
reproduce all discrepancies. The diagnostic exits unsuccessfully while
they remain. The API independently checks that these methods are withheld.
Keep these outcomes separate. Review studentized range quadrature and quantile
inversion with an independent numerical specialist before considering changes.
Do not infer which implementation is correct from the difference alone.

## Three-group numerical investigation

A second computation in [range_reference.py](../../tests/science/range_reference.py)
uses only Python decimal arithmetic. For three independent standard normal
variates, project away their common mean. The remaining isotropic normal
vector has a uniform angle and an independent squared radius with two
chi-square degrees of freedom. The six directed pair contrasts are rays
60 degrees apart, each of length √2. The angle to the nearest ray is uniform
on [0, π/6]. Conditional on the angle, integrate the exponential tail of
the squared radius over an independent chi-square denominator with ν degrees
of freedom. This gives the following survival probability for q ≥ 0.

```text
6/π ∫[0,π/6] (1 + q² / (2ν cos² θ))^(−ν/2) dθ
```

The [reference values](../../tests/science/range.json) use 64 decimal digits,
two Gauss–Legendre rules of orders 32 and 64, and bisection to width below
1e-48. The quadratures agreed to 1e-40. We use pooled residual variance
for Tukey and the two relevant sample variances and Satterthwaite degrees
of freedom for each [Games–Howell contrast](https://rpkgs.datanovia.com/rstatix/reference/games_howell_test.html).

## Unequal sizes and a single contrast

For the second [three-arm case](../../tests/science/range-unequal.json)
the sizes are 6, 8 and 11 and the means are 4, 8.5 and 4. In order,
B minus A, C minus A and C minus B give effects of 4.5, 0 and −4.5.
The null contrast checks an adjusted probability of one. With equal
population variances, the pooled mean square uses 22 residual degrees
of freedom. Multiply that mean square by half the sum of the two
reciprocal sample sizes before taking the square root. With unequal
variances, replace this product by half the sum of the two estimated
mean variances and use the pair's Satterthwaite degrees of freedom.
The range distribution still uses three groups. See the
[SciPy procedures](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.tukey_hsd.html)
and [R sample size adjustment](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/TukeyHSD.html).

The R script checks Kramer through `TukeyHSD` and uses `ptukey`
and `qtukey` on pairwise standard errors for Games–Howell. The
decimal computation uses the integral above for both. A separate
check keeps only A and B. With one contrast, the intervals and
two-sided probabilities agree with the pooled and Welch `t.test`
results, respectively.

| Three-group case | SciPy values agreeing with the integral | R interval limits outside tolerance | R probabilities outside tolerance |
| --- | ---: | ---: | ---: |
| Equal sizes | 24 of 24 | 6 | 3 |
| Unequal sizes | 24 of 24 | 12 | 1 |

The original R fixture tests all twelve Tukey values and the
Games–Howell probability for C minus A. The second checks twelve
values per method. Both fixtures check direction and the reversed
contrast independently against the decimal targets. The original
nine and the additional thirteen R discrepancies persist.
[R documents its quantile accuracy](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Tukey.html)
to four decimal places. The differences are consistent with integration
and inverse approximation error. Neither procedure has clearance.
The comparison covers the specified groups only. Independent review
must adjudicate the reference disagreement and consider larger
families before any change to method availability.

Run the [scientific checks](../maintenance/science.md) separately.
The decimal generators must reproduce both files byte for byte.
`range_check.py` verifies the independent integral and two-group
identities. `posthoc.py` compares directly with the frozen R values
and exits with failure while the discrepancies persist. Preserve
all outcomes for the independent reviewer.
