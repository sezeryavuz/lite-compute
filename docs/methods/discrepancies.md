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

All 24 SciPy estimates, endpoints and adjusted probabilities in the diagnostic
agreed with this computation at the original tolerance. Six R endpoints
and three R probabilities differ from it, including the two quantities above.
[R documents its quantile accuracy](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Tukey.html)
to four decimal places. The differences are consistent with integration
and inverse approximation error. The extra check concerns this three-group
fixture only. It neither supersedes the initial R check nor clears either hold.

Run `python3 tests/science/range_reference.py | cmp - tests/science/range.json`,
then use the installed Python interpreter to run
`tests/science/range_check.py` and the original `tests/science/posthoc.py`
separately. Preserve all three outcomes for the independent reviewer.
