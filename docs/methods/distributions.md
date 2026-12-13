# Probabilities and cutoffs

Use **Distribution probabilities and cutoffs** with one reviewed numeric
column. A calculation describes the specified distribution. Fitting
parameters or estimating sampling uncertainty requires a separate model.

| Family | Parameters | Observations |
| --- | --- | --- |
| Normal | location and positive scale | Quantities in the stated unit |
| Student t | positive df | Dimensionless |
| Chi-square | positive df | Nonnegative, dimensionless |
| F | positive numerator and denominator df | Nonnegative, dimensionless |
| Binomial | whole trials and a probability from 0 to 1 | Integers from zero through the trial count |
| Poisson | positive mean | Nonnegative integer counts |

Density uses reciprocal units of the measured difference. Discrete mass
is dimensionless. For a lower tail use P(X ≤ x). Survival gives P(X > x).
At an integer cutoff k the upper tail **including** k uses k − 1. A
quantile takes a dimensionless probability strictly between zero and one.
State the output unit for a normal quantile. Check singular densities at
a support boundary. One request admits up to 10,000 evaluations.
The result page previews 40 values and the diagnostic pages retain the rest.

## Reading small values

At revision `0f787bf` a regression check found that binomial survival for
899 successes with n = 1,000 and event probability 0.01, and Poisson survival
at 200 with mean 1, both displayed zero. Their actual log probabilities
are about −3823.74 and −869.53. Chi-square and F values in the same
check had no usable log result. Treat extreme tails from
`distribution@1.0.0` as unreliable. That contract is withdrawn.
Keep the original receipt and run a new, explicitly selected calculation
with `distribution@1.0.2`. Both earlier versions are retired.

Since version 1.0.1 the calculation calls the survival function directly. It records
natural logarithms for tiny positive values and withholds normal-scale
output below the normal binary64 range. A proven support or parameter
boundary may give an exact zero. An unresolved tail remains unavailable.

For an underflowed tail the worker uses the incomplete beta relation
for F, t and binomial probabilities and incomplete gamma relations for
chi-square and Poisson. It calls SciPy's special functions, keeping the
power and exponential factors in log form. See
[NIST DLMF 8.17.8](https://dlmf.nist.gov/8.17.E8),
[8.5.1](https://dlmf.nist.gov/8.5.E1) and
[8.5.3](https://dlmf.nist.gov/8.5.E3).
The [tail tests](../../tests/contract/tails.py) compare the logs to
R with a fixed absolute tolerance of 1e-6. They also require explicit zeros
at genuine boundaries and refusal of the old contract.

## Integer cutoffs

For a [binomial](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Binomial.html)
or [Poisson](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Poisson.html)
quantile, look for the first count k with F(k) ≥ p. The distinction
between equality and a small excess matters. Review how the import converted
the probability column to binary64. The result table prints each input with
enough digits to recover that value.

**Review cutoffs calculated before version 1.0.2.** In a study with
999,999,999 independent fair coin tosses, the exact probability of at
most 499,999,999 heads is one half by symmetry. Version 1.0.1 on macOS
arm64 returned 500,000,000 at that probability. Compare three inputs.

| Imported probability | First qualifying count |
| ---: | ---: |
| 0.49999999999999994 | 499,999,999 |
| 0.5 | 499,999,999 |
| 0.5000000000000001 | 500,000,000 |

For a Poisson count with mean 0.5, F(0) = exp(−0.5) begins
0.6065306597126334236037995. The binary64 value written as
`0.6065306597126334` begins 0.6065306597126334242631173.
It is just above the jump. The correct answer is one. The earlier
calculation returned zero on both tested arm64 platforms.

### How a count is checked

The [worker](../../workers/discrete.py) represents each binary input as
an integer ratio. For a binomial event probability a/b, all masses have
the common denominator bⁿ. If n ≤ 8,192 and n log₂ b ≤ 65,536, accumulate
integer weights until each threshold is reached. Handle certain events,
impossible events and the symmetric binomial median directly.

For other cases, start with a power of two at a mode and sum relative
weights outward in both directions. The ratios between successive masses
never increase and are at most one. Flooring each step loses less than one
unit, so the error in step j is below j. The square of the step count
bounds the accumulated loss. At the first zero weight the remaining mass
is bounded by j/(1 − r) where r is the last ratio. Include that bound
rounded up.

If T is the sum retained, E bounds the total loss and C is the retained
partial sum, the true cumulative probability lies between C/(T + E) and
(C + E)/T. Require the **upper** bound at k − 1 to be strictly below p
and the **lower** bound at k to reach p. If necessary repeat with 256 more
bits. Work is capped at three million steps per direction in each walk.
An unresolved cutoff, excessive work or a count above 2⁵³ stops the
calculation with `NUMERICAL_FAILURE`. Review the scale and the supplied
probabilities before deciding whether to retry.

### Reproduce the comparison

The [reference script](../../tests/science/quantile_reference.py) checks
six ordinary R grids against formulas and direct sums. For the boundary
cases it enumerates binomial masses independently and sums Poisson terms
at 112 and 160 decimal digits. It searches each cumulative table using
the exact input float. Test both neighbours of each step and use exact
integer equality for the returned count. The stress cases concentrate
on jumps and do not estimate the frequency of errors in a typical study.

At `53a901e` the six ordinary grids passed. Of 1,673 inputs near jumps,
484 gave an incorrect integer on macOS arm64 and 490 on Linux arm64.
At `322808c` all 1,673 passed on both systems. Adding ordinary,
large-parameter and degenerate cases gives 1,754 comparisons. A separate
check uses 10,000 shuffled probabilities around the central jump above.

After [setup](../maintenance/implementation.md), set `old` to a separate
installation of `627f800` on macOS arm64 for the last check.

```sh
python3 -IB tests/science/quantile_reference.py
python3 -IB tests/science/count_bounds.py
python3 tests/contract/quantiles.py "$exe"
python3 tests/contract/count_limits.py "$exe"
python3 tests/contract/binary_edges.py "$exe"
python3 tests/contract/quantile_upgrade.py "$old" "$exe"
```

The last command reopens two saved studies. It preserves historical
exports, refuses both earlier replay routes, applies the new contract and
compares fresh inputs before repeating the calculation. The keyboard check
also distinguishes both sides of one half in a narrow browser.
