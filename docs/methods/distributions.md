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
with `distribution@1.0.1`. The old version cannot run automatically.

The corrected version calls the survival function directly. It records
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
