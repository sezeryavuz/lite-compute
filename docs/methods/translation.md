# Testing a large measurement baseline

Store the following measurements as exact integers. Add the common
datum `2^52` to every response. Each source measurement remains exactly
representable in binary64. The smallest step immediately above the
datum is 1. A mean, median, fitted value or interpolated quartile can
lie between two representable numbers.

* For association use x from 0 through 7 and responses 0, 1, 2, 5,
  2, 5, 7, 8. Translate both columns. Compare covariance, Pearson r,
  two-sided probability and both interval endpoints. Also check
  variance, SD, IQR and unscaled MAD. For the one-sample test use
  a reference of the datum plus exactly 0.5, supplied as decimal text.
* For classical and HC3 regression keep x unshifted. Check the slope,
  SSE, R², slope SE and all eight signed residuals. The centered cross
  product is 46 and the centered predictor sum of squares is 42, so
  the slope is 23/21. The response sum of squares about its mean is
  119/2. Use the independent leverage formula
  `h[i] = 1/8 + (x[i] − 3.5)² / 42`.
* For Welch, pooled t and both one-way tests translate the two groups
  in [the R script](../../tests/science/oracle.R). The requested effect
  is B minus A. Check both means indirectly by their difference, SE,
  statistic, degrees of freedom, probability and the t interval endpoints.
  With two groups each F statistic equals its matching squared t statistic.
* Double the [WRS2 example](../../tests/science/secondary.R) so that
  every input is integral before adding the datum. Its trimmed-mean
  difference and interval endpoints should double. The absolute test
  statistic, probability and degrees of freedom should stay fixed.
* Independently, the dot product of `[2^52, 1, −2^52]` with `[3, 1, 3]`
  equals 1. Each input and each individual product is exactly representable.

## Fixed comparisons

Run `sh tests/science/reference.sh` with the pinned offline R 4.6.2
image and compare every line with [reference.tsv](../../tests/science/reference.tsv).
The `shift` lines use inputs at their original small scale. Do not
add the datum to the R data. The tests depend on translation invariance.
These variations change no measurement difference, grouping or mask.
The WRS2 reference uses [secondary.tsv](../../tests/science/secondary.tsv).

Require the original tolerance of `1e-12 + 1e-10 × abs(reference)`
on each specified finite value. Missing output, a lost observation,
a changed decision about definedness or an unexpected refusal fails
the case. No rounding before comparison. Use the same targets for
reversed row order after matching residuals to their original records.

## First results and follow-up

The first run at `b2c617d` on macOS arm64 failed 11 of 12 cases in
both row orders. See [the executable comparison](../../tests/contract/translation.py).
This table shows a selected quantity per case. For exact comparisons use
the full-precision references above.

| Implementation | Observation | Independent expectation |
| --- | ---: | ---: |
| describe 1.0.0, IQR | 4 | 3.75 |
| covariance 1.0.0 | 6.428571428571428 | 46/7 |
| pearson 1.0.0 | numerical warning and refusal | r near 0.920184 |
| one 1.0.0, difference | 3.75 | 3.25 |
| linear and hc3 1.0.1, SSE | 14 | 383/42 |
| welch and student 1.0.0, difference | 6 | 299/60 |
| welch_anova 1.0.0, F | 2.6877533206198123 | 1.707456016223603 |
| yuen 1.0.0, difference | −2 | −0.6 |
| dot 1.0.0 | 0 | 1 |

The classical F, both degrees of freedom and probability matched in
both orders. Test the ancillary output independently by comparing
group sample variances, classical eta squared and every signed residual
with `shiftWithin` from the translated R fit. Compare the grouped
preparation IQR and MAD with the same `shiftOrder` targets already
used for the descriptive method. The same tolerances apply.
