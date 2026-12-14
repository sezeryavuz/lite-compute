# Choose the unit of analysis

A table of 12 rows could describe 12 specimens, two visits for six
participants or 12 measurements from one instrument. The row count
alone cannot decide which model applies. Start with the [population
profile](population.md) and write down what was sampled or assigned.

| Structure | What to enter | What to inspect |
| --- | --- | --- |
| Independent specimens | One unique key per specimen, an explanation of the sampling unit and the group assignment process | Unexpected duplicates, missing keys, selection, differences in follow-up and plausible confounders |
| Two visits per participant | A subject key, visit label and ordered contrast such as follow-up minus baseline | Duplicate visits, unpaired subjects, symmetry or normality of differences as appropriate |
| Technical replicates, survey weights, time dependence or clusters | Record the design and flag each source of dependence | Row summaries only for ordinary methods. A cluster of readings may contain little independent information |
| Censored measurements | Preserve censoring tokens and flags | Count records and levels. An ordinary fit to a substituted value can distort the estimate |

A blank or missing sampling key stops inference before dropping a row for
a missing measurement. A row with an unknown participant can still
contribute to a descriptive summary. Check [identification and
completeness](population.md#present-text-and-unknown-identities) separately.

The unit key has to be separate from the response, predictors and group.
Identifier uniqueness is a consistency check. It cannot prove that the
subjects were sampled independently. The browser asks for confirmation
again after changes to the design. The API checks the same declaration,
the selected key values and any reported conflicts. A duplicate or missing
key stops ordinary inference even when a response is missing in that row.

**Example.** For Assay, select the specimen rows, specify B followed by A
and identify each specimen by `sample`. Confirm independence across
specimens. Review the missing measurements and choose common complete
cases. The effect is the mean for B minus the mean for A. If the IDs were
technical replicates from two shared batches, report the observed row
distributions. To change the question to batch means, create an explicit
aggregated version, document why each batch deserves equal weight and
check how many independent batches remain. Two batches cannot support
two separate within-group variance estimates.

## Decide before running

* Record whether groups were observed or assigned. The sampling frame,
  target population, possible confounders and limits to extrapolation
  belong in the design notes. These details alone cannot support a causal
  claim.
* Specify the effect, ordered groups, units and covariates. Use pooled
  variance only for a justified common-variance model. A preliminary
  normality or variance test cannot make this decision for you.
* For related ordinary tests, name the family and freeze its membership.
  Review both raw and adjusted probabilities. A marginal 95% interval
  refers to one effect. It does not provide simultaneous coverage.
* Mark an analysis chosen after seeing results as exploratory. Keep prior
  runs and explain the change. Check missingness, skew, influential values,
  residual structure and the possible effect of selection on the result.

## One family of ordinary tests

Declare the family, ordered IDs and endpoints before analysis. Include
every planned test, including large probabilities. For the default
family-wise criterion, choose Holm. Benjamini–Hochberg targets the
expected proportion of false discoveries among rejections (zero if no
rejections). Choose it only for independent tests or after justifying
appropriate positive dependence. A shared control or correlated outcomes
need review. Never feed adjusted or simultaneous results into either
method.

Use one row per hypothesis, in the declared order, up to 1,000. Supply a
dimensionless column of ordinary, unrounded p-values in (0, 1]. A zero
from underflow requires a better resolved value. Select **Source of
probabilities** and enter one unique ID per line. The API accepts
`inputKind` equal to `ordinary`. Omitting this field carries the same
declaration for older recipes. An analyst must verify this origin. The
numbers alone cannot reveal prior adjustment.

Optionally identify two further columns, in the same unit, containing
each effect's original marginal 95% limits. The result carries these
through in the same order. No intervals are inferred from p-values.
Missing endpoints, reversed limits or missing tests stop the calculation.
Receipt exports omit hypothesis labels, per-test results and intervals.
A recipe includes labels as metadata. Review disclosure rights before
sharing it. Check the numerical comparisons against R's `p.adjust` with
`python3 tests/contract/families.py ./litecompute`.

## Reproducible refusals

Run `python3 tests/contract/design_rules.py ./litecompute` after installation.
It uses an ephemeral library and synthetic data. It checks incompatible
options, dependency flags, repeated IDs, units, ambiguous design terms,
invalid support, probability endpoints and unresolved families. Use
[the API guide](../api.md) for authentication and bounded requests.

## Check a full-width design

Run `python3 tests/contract/width.py ./litecompute` for the small profile.
The construction uses 64 distinct sampling units indexed from 0 to 63.
For column `j`, use +1 when the binary representation of `i AND j` has
an even number of ones and −1 otherwise. The product of two distinct
columns is the column indexed by their bitwise exclusive OR. Every
nonzero index has equal positive and negative counts, so these columns
are orthogonal. Choose `y = 10 + 2 x1 − 3 x2 + x63`.

With the intercept and columns 1 through 31, the residual is exactly
column 63. Hence SSE is 64, R² is 13/14 and all 64 leverages are 1/2.
Each classical standard error is √(1/32). Each HC3 error is 1/4 since
squared residuals divided by squared leverage complements are all four.
Replacing column 31 by the product of columns 1 and 30 preserves the fit.
Adding another distinct predictor to that design crosses the 32-column
ceiling. The test also expands a single 32-level factor to the same
width and checks every treatment contrast.

The matrix case checks all 120 correlations among 16 orthogonal columns
of the design. The vector cases use
150,000 observations for a norm and 125,000 rows by eight columns for
a covariance matrix. One additional row crosses the corresponding
small-profile limit. The numeric row filter must declare the unit `1`.

## Adjusting probabilities near zero

Consider three hypotheses with reviewed binary64 probabilities *s*,
*s* and 1, where *s* is 2⁻¹⁰⁷⁴. This is the [smallest positive
binary64 number](https://numpy.org/doc/stable/reference/generated/numpy.finfo.html).
Treat the supplied probabilities as fixed inputs. This example cannot
establish the accuracy of a researcher's source probabilities.

* Holm compares the smallest value with a family of three. The
  next two multipliers are two and one. A cumulative maximum gives
  3*s*, 3*s* and 1. Each result can be stored exactly.
* In the [Benjamini–Hochberg procedure](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.false_discovery_control.html),
  multiply by three and divide by rank. Use the minimum across this
  and all higher ranks, capped at one. The first two values become
  3*s*/2. There is no binary64 number halfway between *s* and 2*s*.
  Rounding to 2*s* changes the natural logarithm by ln(4/3).

The [independent calculation](../../tests/science/family_tails.py)
enumerates distinct levels. For Holm use the number of hypotheses
at or above that level. For Benjamini–Hochberg use the number at or
below it. This accounts for ties without relying on the sorting
order. It stores each answer as a rational multiple of *s* and its
logarithm at 90-digit working precision. Two cases rescale the
[original R comparisons](../../tests/science/oracle.R) with
[`p.adjust`](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/p.adjust.html)
by 100*s* or 500*s*. Neither rescaling needs a probability cap below
the original adjusted result. Keep the exact fractions when scaling.

### Earlier family results

The [service test](../../tests/contract/family_probabilities.py) checks
nine families in both orders, 70 adjustments per procedure. At
`9b60b27` on macOS arm64 all Holm adjustments passed. Against the
`1bf07f5` references, `bh@1.0.0` missed 18 logarithms across the
`half`, `late` and `third` families. The three-test example returned
ln(2*s*) ≈ −743.746925 instead of ln(3*s*/2) ≈ −744.034607.
The error exceeds the [absolute limit](verification.md) of 10⁻⁶.
A replay with the same error could still match exactly.

```sh
python3 -IB tests/science/family_tails.py | cmp - testdata/family-tails.json
python3 tests/contract/family_probabilities.py ./litecompute
```

### Log adjustments by hypothesis

Keep each hypothesis ID beside its original input. In `bh@1.0.1` the
first two adjusted probabilities in the three-test example are both
reported as ln(3*s*/2). The last is 1. The table shows **See log** when
a positive probability falls below 2⁻¹⁰²². Compare on the natural log
scale. For example, to check an adjusted value against 0.05, compare
its logarithm with ln(0.05). Converting the logged value back into a
binary64 probability can lose the very distinction you are checking.

The implementation walks the small inputs from the highest rank down.
It keeps the running minimum of *m p*ⱼ / *j* as a fraction, where *m*
is family size and *j* the rank. A normal input cannot introduce a
smaller value than the smallest normal number, since *m* ≥ *j*. This
lets the calculation stop tracking exact fractions outside the small
tail. Ordinary adjustments still use the pinned SciPy implementation.
Holm uses only integer multipliers in this range. Its version is unchanged.

The [short-family check](../../tests/science/check_adjustments.py)
uses eight input levels and every combination of one to seven with
repetition. It checks both orders against the independent calculation.
The [transfer test](../../tests/contract/family_replay.py) uses 997 tied
inputs at 2*s* and three at 1. The first 997 answers must equal the
logarithm of 2000*s*/997 within 10⁻⁶. See the [response fields](../api.md#read-an-adjusted-family)
before processing a result in another tool.

Use `python3 tests/contract/family_tail_upgrade.py "$older" ./litecompute`
to check a library across builds. Use a locally verified executable
from `cc56008` or `9b60b27` as `older` with the `f667ef7` replacement
and the `0138d6f` test. The first pair also spans the correction to
grouped spread. This family uses the original table, so the preparation
hash of the studied data stays the same for either pair.
