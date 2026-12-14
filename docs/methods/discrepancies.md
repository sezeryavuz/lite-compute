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

## Finite degrees of freedom and rare contrasts

The [adaptive reference](../../tests/science/range_adaptive.R) uses R 4.6.2
on Linux arm64 in a disconnected container. It uses neither `ptukey` nor
`qtukey`. Write `s = √(U/ν)` with U an independent chi-square variable
with ν degrees of freedom, as in the [definition](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Tukey.html).
For k independent normal observations condition on their maximum x.
For the range divided by s to exceed q, at least one observation must
lie below x − qs. Its conditional probability at fixed s, averaged over
the maximum, is

```text
k ∫ φ(x) Φ(x)^(k−1) [1 − (1 − Φ(x − qs) / Φ(x))^(k−1)] dx.
```

Here φ and Φ are the standard normal density and distribution function.
Evaluate the bracket with `log1p` and `expm1`. Average over s in a
coordinate centred at one and scaled by √(2ν), splitting at the centre.
The two [adaptive integrals](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/integrate.html)
use relative tolerance 2e−13 and absolute tolerance 2e−26. The excluded
mass at the integration boundaries was below 1e−32 on this grid.
This bound covers truncation only. Adaptive quadrature error estimates
are numerical diagnostics. Five two-sample cases also check the t identity.

The [frozen calculation](../../tests/science/range-adaptive.tsv)
includes 18 points for k from 2 to 10, then all 24 pairwise estimates
for three study designs and the two variance assumptions. The first
18 lines give k, ν, q, the upper probability and the 95th percentile.
The others give effect, ν, lower endpoint, upper endpoint and adjusted
probability. It agrees with all 60 fields of the two three-group decimal
calculations, including ν. With a fourth arm of seven measurements the
pooled error has 28 degrees of freedom. For C minus B, the pooled
interval excludes zero, while the unequal-variance interval crosses it.
The variance assumption must be justified before examining either result.

### Where the implementations diverge

At `322a9ed` the 18-point comparison gave these results. Both reference
files were reproduced byte for byte with the pinned R image.
The [built-in calculation](../../tests/science/range-builtin.tsv) gives
k, ν, q, upper probability, ordinary cutoff, a more tightly solved root
of the same R CDF and the built-in probability and cutoff at infinite ν.

| Comparison with the adaptive calculation | Missed tolerance | Tested |
| --- | ---: | ---: |
| R `ptukey` upper probabilities | 16 | 18 |
| R `qtukey` cutoffs | 17 | 18 |
| Tighter R `uniroot` applied to `ptukey` | 13 | 18 |
| SciPy 1.18.0 `studentized_range.sf` | 7 | 18 |
| SciPy 1.18.0 `studentized_range.ppf` | 4 | 18 |
| SciPy 1.18.0 contrasts, intervals and probabilities, both directions | 0 | 192 |

The last three rows used macOS arm64. Narrowing a root search helps only
some discrepancies. For three groups with ν = 15, the ordinary R cutoff
is 3.6733776249744579, the tighter root is 3.6733776589044043 and the
adaptive result is 3.6733776588971025. With two groups and ν = 2 even
the tighter root misses the algebraic cutoff. Here the exact upper
probability is 1 − q / √(4 + q²).

At five groups with ν = 25,001 the R outputs at q = 4 and probability
0.95 exactly match its infinite-ν answers. At ten groups the SciPy
results matched its infinite-ν answers at ν = 100,000, 100,001 and
149,990. The [SciPy documentation](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.studentized_range.html)
describes a large-ν approximation. Keep the observed boundary test even
if that description changes. At ν = 100,000 the calculated finite cutoff
is 4.4742259059841043 and SciPy reports 4.474124221725905. Fixed
limits on the number of groups alone would leave these cases exposed.

### Independent bounds for two very small tails

The directed events (Xᵢ − Xⱼ) / s > q have a common one-sided t
probability at q / √2. Sum their probabilities to upper-bound the
union. For a lower bound, subtract the sum of upper bounds for all
two-event intersections. Opposite directions for one pair are disjoint.
For every other pair of events the sum of the two differences must
exceed 2qs. Its numerator has variance 6 when they share a maximum
or a minimum, 2 when they share a coordinate with opposite signs,
and 4 for disjoint coordinates. Thus a t upper tail at 2q divided by
the square root of that variance bounds the intersection. The code
checks each count by enumerating the contrast vectors.

For even ν = 2m and a positive cutoff t, put z = ν / (ν + t²). The
[one-sided probability](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/TDist.html)
is half the regularized [incomplete beta function](https://dlmf.nist.gov/8.17)
with arguments z, m and 1/2. Expand the factor (1 − x)^(−1/2) in
positive powers of x before integration. The first term is
z^m / [2m B(m, 1/2)]. Multiply term j starting at j = 0 by

```text
z (2j+1) (m+j) / [(2j+2) (m+j+1)]
```

to obtain the next term. Bound the remaining sum by the next term
divided by 1 − z. The [rational check](../../tests/science/range_grid.py)
uses exact fractions through a remainder below 1e−48 per tail. It
also checks the closed form at k = 2, ν = 2, q = 3.

| k, ν, q | Bounds rounded outwards | Adaptive R | SciPy |
| --- | --- | ---: | ---: |
| 4, 500, 11 | [2.54335e−13, 2.54401e−13] | 2.5439033e−13 | 1.8207658e−13 |
| 10, 500, 14 | [1.4490400e−19, 1.4490574e−19] | 1.4490551e−19 | 0 |

The intervals rule out both SciPy probabilities and both R built-in
probabilities (about 1.33e−10). Values in this table are rounded only
for reading. The comparison uses the frozen full-precision results and
the [original tolerances](verification.md), including log differences
below 1e−8. Both all-pairs procedures remain unavailable.

### A separate integral over the extreme observations

A second [finite-range check](../../tests/science/extrema.py) conditions
on both extreme values. For k independent standard normal measurements,
let c be the midpoint of the minimum and maximum, and r their difference.
There are k(k−1) ways to choose the observations at the two extremes.
Their joint density contributes φ(c−r/2)φ(c+r/2). The other k−2 values
must each fall between these two limits. The change to c and r has
unit Jacobian. At fixed r and positive q, exceedance requires the
independent chi-square variable to be smaller than ν(r/q)². Thus the
upper probability is the integral over all c and positive r of

```text
k(k−1)/(2π) exp(−c²−r²/4)
    × [Φ(c+r/2)−Φ(c−r/2)]^(k−2)
    × P(χ²ν < ν(r/q)²).
```

The Gaussian factor allows [Hermite quadrature](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.roots_hermite.html)
in c. Split the r integral near q to resolve the scale distribution as
ν increases. Use [Legendre quadrature](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.roots_legendre.html)
on each interval and the [lower incomplete gamma ratio](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.gammainc.html)
for the final probability. Beyond r = 22, the union bound for the
directed differences is at most 90 × erfc(11)/2, below 10⁻⁵⁰. This
only bounds truncation. At q = 0 check total mass. For the 95th
percentile use a [bracketed root](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.brentq.html)
on [0,16] and verify the upper probability at the returned value.

The [targets](../../tests/science/extrema_targets.py) at `5ed298d` bind
the earlier R table by digest and derive the pairwise scales and degrees
of freedom from exact sample totals. At `81af4e8` on macOS arm64 the
orders (128, 24) and (256, 48) both passed all 18 settings and 24
contrasts, including four zero effects. Maximum absolute differences
from R were 3.83 × 10⁻¹⁴ for ordinary probabilities, 7.11 × 10⁻¹⁵ for
the two log tails, 1.43 × 10⁻¹³ for cutoffs and 8.00 × 10⁻¹⁵ for
interval endpoints, rounded upwards here. Both small tails fell strictly
inside the rational bounds. One run with the pinned interpreter took
3.70 s and peaked at 93,306,880 bytes resident.

This is a test of the reference on this grid. It uses SciPy elementary
functions and integration nodes, independently of the R implementation.
It does not call SciPy's studentized range distribution and supplies
no production estimator. Both direct discrepancies above were reproduced
on the same system. Preserve the method holds and seek independent
adjudication of the reference and implementation.

### Repeat the diagnosis

Use the [isolated R environment](../maintenance/science.md) to reproduce
the two tables. The Python identity check uses only the standard library.
Run the comparison separately with the bundled interpreter. It exits
unsuccessfully on the discrepancies above.

```sh
sh tests/science/reference.sh range > build/observed-range.tsv
cmp tests/science/range-adaptive.tsv build/observed-range.tsv
sh tests/science/reference.sh range-builtins > build/observed-builtins.tsv
cmp tests/science/range-builtin.tsv build/observed-builtins.tsv
python3 -IB tests/science/range_grid.py
python3 -IB tests/science/extrema_targets.py
OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 \
    "build/$target/python/bin/python3" -IB tests/science/extrema.py
"build/$target/python/bin/python3" -IB tests/science/range_grid.py --diagnose
```
