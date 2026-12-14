# When a small difference changes a result

## Check an earlier calculation

Start with the saved measurement rows, units and direction. Open a run,
select **Review**, check the design, confirm the conversion to binary64
and preview the exclusions. The new calculation has a new identity.
Keep the earlier export with the original report. Historical methods
remain readable. Direct replay and imported replay of these retired
versions are blocked.

| Question | Retired versions | Current version | What to inspect |
| --- | --- | --- | --- |
| One measurement against a reference, `one` | 1.0.0 through 1.0.2 | 1.0.3 | The decimal reference, direction, differences and mean |
| Matched measurements, `paired` | 1.0.0 and 1.0.1 | 1.0.2 | Pair key, visit order and mean difference |
| Independent means, `welch` and `student` | 1.0.0 and 1.0.1 | 1.0.2 | Contrast, equal variance assumption, SE and df |
| Trimmed means, `yuen` | 1.0.0 and 1.0.1 | 1.0.2 | Trimmed locations, effective sizes and sampling variance |
| Sample covariance, `covariance` | 1.0.0 and 1.0.1 | 1.0.2 | Paired observations, product units and divisor |
| Linear association, `pearson` | 1.0.0 through 1.0.3 | 1.0.4 | Departure from a straight line, interval and test |
| One-way comparisons, `anova` and `welch_anova` | 1.0.0 through 1.0.2 | 1.0.3 | Group locations, within-group spread and F |

Also check the [earlier translation](translation.md) and
[very small probability](log-tests.md) cases. The numerical checks here
use synthetic observations. They do not validate a study design.

## A unit left out of the total

Set M = 2⁵⁶. The mean of M, 1, −M is 1/3. A running floating-point sum
can turn the middle addition into zero net change. In `08612c0`, moving
that observation to the end changed several tests. Trimmed means and
a sample covariance also failed explicit checks. On the four pairs
(M, 1), (1, 1), (M, −1), (−1, −1), the second column sums to zero.
The cross-product sum is 2 and the covariance is 2/3. Both row orders
in the test previously returned zero.

A second check caught an earlier rounding step in `965604e`. Subtract
a reference of 1 from M, 1, −M. The correct mean is −2/3. Rounding each
difference before adding gave zero. For visits (M, −M, 3) minus (0, 1, 2),
the mean is zero. Rounding each difference gave 1/3. Repeating the test
with genuine floating-point observations also checks that the calculation
uses the stored value. For example, 2⁵⁶ ends in 936 even though its short
decimal representation can end in 940.

The one-sample and paired tests carry the typed operands through the
subtraction, sum and sum of squares. A decimal reference is interpreted
as written. For a float column the input is the exact value of its stored
binary64 bits. The calculation traps lost digits in this reduction.
Normal scores and the plotted values still use binary64. If separate
differences map to one plotting value the job stops. The signed-rank
test applies the declared decimal rounding rule and also rejects
unintended merges of distinct absolute differences.

## Change of scale

Let A = (−4, −3, −2, −1, 0, 0, 1, 2, 3, 4) and B = 3 + 2 A. Use the
pairing only in the paired example. The group sample variances are
60/9 and 240/9. The independent B minus A contrast is 3 with variance
10/3. Its [Welch denominator degrees of freedom](https://www.itl.nist.gov/div898/handbook/eda/section3/eda353.htm)
are 225/17. The pooled calculation has 18. The paired difference has
variance of its mean 2/3 and 9 degrees of freedom. Pooled d divides the
contrast by the pooled standard deviation. Paired dz divides it by the
sample SD of the paired differences. Both are standardized point estimates.
The displayed confidence interval applies to the original contrast.

A common rescaling by a positive factor changes dimensional quantities.
It should leave t, F, df, p and standardized differences unchanged. Of
55 comparisons on `08612c0`, 14 failed on each tested arm64 platform.
Four stopped at a check intended for ranked magnitudes. Ten stopped at
intermediate powers in the variance calculation or the
[adjusted skewness](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.skew.html)
diagnostic. Scale the data by a power of two before computing skewness.
Form the variance ratio for the Welch and
[trimmed comparisons](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.ttest_ind.html)
with exact integer fractions. The 20% trimmed check uses six central
positions and winsorized sums of squares of 26 and 104.

## Between and within groups

Keep the same two groups but add 2ᵐ to each measurement in B. With only
two groups the common and unequal variance [one-way tests](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/oneway.test.html)
have F equal to the square of their corresponding t. Here both yield
3(2ᵐ + 3)²/10 with different denominator df. At m = 26 the earlier
classical test returned 1333302640467539.5 against a target of
1351080009007106.8. At m = 32 and 40 it stopped. The corrected procedure
forms the within-group sum from the separate groups. Subtracting two
rounded totals can discard nearly all the within-group variation.

## A coefficient that rounds to one

Use eight balanced observations, x and e independently taking values
−1 and 1 in every combination twice. Set y = a x + e. Then the
[correlation test](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/cor.test.html)
has 6 degrees of freedom, r = a / √(a² + 1) and t = a √6.
At a = 2²⁰ the earlier natural log p was about −84.33935 where the
target is about −84.34081. Out of twelve near-perfect cases eight
missed a reference or withheld the test.

Form Sxx, Syy and Sxy as centred sums. The ratio used in the test is
Sxy / √(Sxx Syy − Sxy²). Using the exact cross-products until that
division keeps the small residual available. Fisher z is the inverse
hyperbolic sine of this ratio. A nonzero departure can coexist with
a displayed coefficient of 1 or −1. Look for `ROUNDED_CORRELATION`
and inspect the diagnostics. Exactly collinear observations have no
finite test or Fisher interval. Even a very small p cannot justify the
independence or bivariate normal assumptions on its own.

## Beyond a finite squared statistic

In a second fixture, x = (−1, 0, 1, 0) and y = (−M, e, M, −e).
Append zero pairs to increase the degrees of freedom without changing
the correlation. Use exact powers of two with M/e = 2ᵏ and k from
31 to 2097. Negating y changes the direction. In either direction, the
absolute test statistic is √df × 2ᵏ. With four pairs and k = 600 the
two-sided log probability is about −832.47. Version 1.0.3 could lose
that value while squaring a finite statistic. At still larger ratios it
could also refuse a request for just the coefficient.

Pearson 1.0.4 retains the exact squared ratio until inference is requested.
The Student probability is the regularized incomplete beta integral
at z = 1 / (1 + 4ᵏ), with shapes df/2 and 1/2. For ratios of at least 2⁴⁸⁰,
replacing the factor (1 − u)⁻¹ᐟ² by 1 changes the log integral by at most
−log(1 − z)/2. The [decimal check](../../tests/science/reference_affine_limits.py)
uses both endpoint bounds. At df = 2 the null correlation is uniform
and the independent formula for p is 1 − |r|. Compute this difference
by rationalization to avoid subtracting two rounded numbers.

When |t| itself is outside binary64, read `logAbsStatistic`, the natural
logarithm of |t|. The statistic is null. Read the sign from the estimate.
A missing decimal p with a finite `logP` indicates a small, positive
probability. Both rounded Fisher interval endpoints can coincide. This
does not establish an exact fit. The examples test arithmetic and make
no claim about a population from four synthetic rows.

## Reproduce

Use the [fixed references and tolerances](verification.md). The independent
[R script](../../tests/science/oracle.R) includes nine unscaled fits,
four separated means and six near-perfect magnitudes. A check of the
one-sample reference caught that the initial R interval was for the
unshifted mean. Applying `t.test(b-1)` aligned both endpoints with the
contrast before testing the application. The [decimal tail check](../../tests/science/tiny.py)
and explicit pairwise distances give separate comparisons.

```sh
python3 -IB tests/science/reference_unit_scale.py
python3 -IB tests/science/centred_checks.py
python3 -IB tests/science/tiny.py
python3 -IB tests/science/reference_affine_limits.py
for test in unit_scale centres nearly_affine affine_limits contrast_bounds subnormal translation
do
  python3 -B "tests/contract/$test.py" ./litecompute || exit 1
done
```

For the historical checks build separate local binaries at `08612c0`,
`965604e` and `0e7c184`. Use the [test environment](../maintenance/implementation.md)
with Chrome and the development dependencies. Set `prior`, `intermediate` and
`projection` to those respective executables. Use empty test libraries only.

```sh
python3 -B tests/contract/centering_upgrade.py "$prior" ./litecompute
python3 -B tests/contract/difference_upgrade.py "$intermediate" ./litecompute
python3 -B tests/contract/affine_upgrade.py "$projection" ./litecompute
python3 -B tests/contract/digits_browser.py ./litecompute
```

The tests cover historical export bytes, refusal of obsolete contracts,
the separately requested jobs and replay with the new method. Independent
scientific review remains open.
