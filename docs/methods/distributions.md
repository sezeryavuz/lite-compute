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

## Which inputs changed the answer?

In **Study history**, open the current result and choose **Compare runs**.
Choose the other run as the reference, then **Compare with current**.
Use **Find changed evaluations** to inspect the entire pair, including
positions after the preview. Each page checks both files. An input and
its result appear together. The table lists changes, rows evaluated
on just one side and any unresolved shared tails.

* For the binomial distribution with two trials and probability 0.5,
  the lower tail at zero is 0.25. A requested quantile of 0.25 gives
  zero. A request of 0.250001 gives one. A move from 0.5 to 0.75 keeps
  the cutoff at one.
* For a chi-square variable with two degrees of freedom, survival at
  x equals exp(−x/2). At 1,600 and 1,602 the natural logs are −800 and
  −801. Both tails are positive. The second probability is 1/e times
  the first.
* A filter can change the positions in the two result files. Suppose
  the reference evaluates rows 1, 2, 3 and 5, and the correction
  evaluates 1, 3, 4 and 5. Row 3 remains a shared position, even
  though it moves from the third to the second evaluation.

Check that the same observation occupies a position before attributing
a change to it. Compare the original records for edits lost in
floating-point conversion. Changing a distribution, parameter or unit
requires separate interpretation. See the [complete comparison
contract](../api.md#find-changes-beyond-the-preview).

## Reading small values

At revision `0f787bf` a regression check found that binomial survival for
899 successes with n = 1,000 and event probability 0.01, and Poisson survival
at 200 with mean 1, both displayed zero. Their actual log probabilities
are about −3823.74 and −869.53. Chi-square and F values in the same
check had no usable log result. Treat extreme tails from
`distribution@1.0.0` as unreliable. That contract is withdrawn.
Keep the original receipt and run a new, explicitly selected calculation
with `distribution@1.0.5`. All five earlier versions are retired.
See the [precision examples](precision.md) for previously unavailable F
and chi-square outputs and possible sign changes in normal cutoffs.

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

## Extreme F, chi-square and normal values

**Recheck very small F and chi-square values and very large normal
measurements or parameters calculated with version 1.0.3 or earlier.**
Open the archived result, select **Review distribution@1.0.5**, check
the operation, parameters and units, then choose to run a new analysis.
The original receipt, data and export stay available. The old calculation
cannot run as the new one.

For an [F distribution](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Fdist.html)
with 1 and 2 degrees of freedom, the lower-tail probability is
√(x / (2 + x)). Inverting this gives 2p² / (1 − p²). On macOS the
earlier version returned one cutoff for two different probabilities.
The last column shows the nearest binary64 values in compact decimal form.

| Lower-tail probability | Earlier result | Checked cutoff |
| ---: | ---: | ---: |
| 2⁻⁵³⁷ | 4.450147717014402e−308 | 1e−323 |
| 2⁻⁵³⁰ | 4.450147717014402e−308 | 1.61895e−319 |

At p = 2⁻¹⁰⁷⁴ both the F(1, 2) cutoff and the chi-square cutoff with
one degree of freedom lie below the smallest positive binary64 number.
The calculation stops. Treating zero as the answer would change the
event. For probabilities and densities the software can retain a
logarithm even when it withholds the ordinary-scale number.

### How scale affects the calculation

For extreme F arguments use the smaller of two complementary beta
arguments. Compute its log from the log ratio of the two scaled terms.
For the [chi-square distribution](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Chisquare.html)
the analogous argument is x / 2. It too can round to zero before
integration. The [worker](../../workers/scaled.py) keeps the leading
power in log form and checks the error from the remaining factor. A
small positive inverse must recover the requested log probability
within 1e−8. If the cutoff cannot be resolved, the request fails.

For normal input x = −2¹⁰²³, location 2¹⁰²³ and scale 2¹⁰²³ the
standard score is −2 even though subtracting the location first
overflows. Divide first in this case. For a normal cutoff use a
[fused multiply and add](https://docs.python.org/3.13/library/math.html#math.fma)
and check the standard score against the
[smaller tail](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.log_ndtr.html).

### Independent comparisons

The [R 4.6.2 script](../../tests/science/limits.R) computes scaled
formulas, including the limiting factors for small arguments. The
[decimal check](../../tests/science/scaled_limits.py) independently
integrates or inverts the expressions. It agreed with all 463 values in
the [frozen table](../../tests/science/limits.tsv). Two disconnected
runs on Linux arm64 reproduced its SHA-256
`ee0e6b2ae0e7d964e3c6694b7514081481857ea4723c3c7a96c2cbfb4e2a4e36`.

At `1828cb0` nine refused batches accounted for 116 unavailable values
and 50 additional values missed the comparison. At `0e7b95f` the
[REST check](../../tests/contract/scaled_inputs.py) passed all 463
on macOS. A separate [rational check](../../tests/contract/tiny_f.py)
compares seven exact cutoffs with powers of two and two required refusals.
The earlier build missed six cutoffs and both refusals. The updated
build passed all nine. These checks apply to the stated cases. They
cannot establish validity for every possible parameter combination.

```sh
sh tests/science/reference.sh limits | cmp - tests/science/limits.tsv
python3 -IB tests/science/scaled_limits.py
python3 tests/contract/scaled_inputs.py "$exe"
python3 tests/contract/tiny_f.py "$exe"
python3 tests/contract/scaled_upgrade.py "$previous" "$exe"
```

Use a separately built `4cfe54a` executable for `previous`. The last
test opens two disposable libraries. It compares the old export
before and after review, then checks a no-cache replay and the two
distinct values at a 320-pixel browser width.

## Extreme Student cutoffs

**Review very small Student probabilities and large t values calculated
with distribution 1.0.2 or earlier.** A probability can have a finite
cutoff even when its square cannot be stored. This affects the distribution
calculator. Separate statistical tests have their [own version history](compatibility.md).

For example, take a central Student distribution with 0.5 degrees of
freedom. Enter two dimensionless lower-tail probabilities using reviewed
binary64 input. Select **Quantile**. The values here are rounded for reading.

| Probability | Historical result at `96218f9` | Checked cutoff |
| ---: | ---: | ---: |
| 1e−100 | −4.740376e153 | −1.028491e199 |
| 1e−90 | −4.740376e153 | −1.028491e179 |

The matching numbers in the middle column are a numerical error. Other
studies may show an unavailable tail or refuse a finite cutoff. Keep
the earlier receipt and select **Review distribution@1.0.5**. Compare
the probability column, degrees of freedom and method before running again.
An older version cannot be selected for a new calculation or replayed
as the current one.

### How the smaller tail is checked

For df ν and magnitude x, let z = ν / (ν + x²) and a = ν / 2.
The smaller tail is half the regularized incomplete beta integral
I_z(a, 1/2). At large x, compute log z from the difference between
2 log x and log ν, avoiding x². The [Student worker](../../workers/student.py)
uses [SciPy's inverse beta](https://docs.scipy.org/doc/scipy/reference/generated/scipy.special.betaincinv.html)
on the smaller tail when the probability is below 1e−8 or ν is below
0.25. In this calculation it also checks the forward log probability
to 1e−8. The median is zero. Other central inputs use the standard SciPy quantile.

Two cases need additional care.

* At exceptionally small z, the factor (1 − t)^(−1/2) inside the integral
  lies between 1 and (1 − z)^(−1/2). Integrating just t^(a−1) bounds the
  log error even when z rounds to zero. The worker only uses that bound
  directly for an inverse when both z and z/a have upper bounds below
  exp(−40).
* When the target probability is subnormal and the previous bound is
  insufficient, solve for log x with [Brent's method](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.brentq.html)
  over 0 through log of the largest finite float. Evaluate the residual
  in log probability. Refuse an invalid bracket, failed convergence after
  128 iterations, an out-of-range root or a failed forward check.
  The lower limit applies only to these extreme targets.

### Reference discrepancies

The [R 4.6.2 script](../../tests/science/oracle.R) records the direct
`qf` and `qt` values and an alternative inverse beta calculation.
The [independent checks](../../tests/science/continuous.py) integrate
the tails with decimal arithmetic. They use the gamma recurrence with
two shifts and [Stirling corrections](https://dlmf.nist.gov/5.11.E1),
a series for the [incomplete gamma function](https://dlmf.nist.gov/8.7.E1)
and a binomial expansion for the beta integral. The normal check uses
the complementary error function and a bounded expansion for the
four smallest probabilities. The [values](../../tests/science/reference.tsv)
include all original disagreements.

* For F shapes (2, 2), (12, 2), (2, 12) and (7.5, 13.5), 34 of 88 direct
  R cutoffs missed the log probability by more than 1e−6 or rounded to
  zero. The R script exactly reproduced all 88 results by forming a
  reciprocal of a complementary beta quantile and subtracting one.
  Small values lose precision at that subtraction. Use the equivalent
  [F and beta relation](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Fdist.html)
  on the smaller tail. All 88 of these alternatives pass the independent
  integral check.
* At ν = 4.5, direct `qt` on 2^−1000 and 2^−950 missed the reference
  check of 1e−8 in log probability. The ordinary density is zero at
  those outputs in R, while the log density is finite. The [R implementation](https://github.com/wch/r-source/blob/trunk/src/nmath/qt.c)
  requires a positive density for its final refinement. The alternative
  beta results passed independently. This reference check is stricter
  than the application's 1e−6 limit on log probabilities.

For a new comparison, follow the [reference setup](../maintenance/science.md)
and keep the original output. Use a separate `96218f9` executable as
`old` for the last command on macOS arm64.

```sh
python3 -IB tests/science/continuous.py
python3 tests/contract/inversion.py "$exe"
python3 tests/contract/wide_t.py "$exe"
python3 tests/contract/tiny_t.py "$exe"
python3 tests/contract/continuous_upgrade.py "$old" "$exe"
```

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
