# When the sign of a cutoff can change

If you used `distribution@1.0.4` or earlier, keep the saved result and
export. Review a new calculation when the location and scaled normal score
nearly cancel, or when F or chi-square degrees of freedom are very small.

1. Open the saved run and select **Review distribution@1.0.5**.
2. Check the source unit, operation, parameters and stored probabilities.
   Confirm the binary64 conversion only if those are the intended inputs.
3. Preview, run and compare the two receipts. Verify the new calculation
   from its own export. A retired calculation cannot silently run under
   the new definition.

## Three adjacent probabilities

Take a normal distribution with scale 2⁹⁰⁰ m and location 37 times the
scale. The standardized score is nearly −37. Rounding this score first
can turn three distinct outcomes into one, even with a fused multiply
and add. For the first input the earlier macOS calculation returned
about **+6.006 × 10²⁵⁶ m**. The corrected sign is negative.

| Stored lower-tail probability | Corrected cutoff (m) |
| ---: | ---: |
| 5.7255712225245764e−300 | −1.5187104103166822e253 |
| 5.725571222524577e−300 | 1.125240785621031e253 |
| 5.725571222524578e−300 | 3.769191981558744e253 |

This example deliberately magnifies a difference in the last place.
Precision of the calculation cannot recover a probability that was
rounded during data collection. Inspect the original measurements.

[The worker](../../workers/normal_cutoff.py) checks the sign and
forward probability of the standard score. Close to the median it
compares the signed area directly. If the translated value vanishes
or its magnitude is below 1/1024 of the location magnitude, the worker
refines the score before applying the location and scale. The exact
median is the location. Refinement uses 86 decimal digits and a
[positive series](https://dlmf.nist.gov/7.6.E2) through magnitude 10.
Beyond 10 it brackets the
[continued fraction](https://dlmf.nist.gov/7.9.E1) for the ratio of the
smaller normal tail to the density. It accepts a correction below 1e−46
within four evaluations and checks the precision left after translation
and binary rounding. A failed check stops that calculation.

The [independent values](../../tests/science/reference_normal_offsets.py) use
Machin's formula for π, [alternating integration](https://dlmf.nist.gov/7.6.E1)
or [integration by parts](https://dlmf.nist.gov/7.12.E1), then bisection
of the local probability difference. They bracket each displacement
until both limits round to the same binary64 value. The independent
code does not load the numerical runtime. At `75c6f78`, 42 of 45 scaled
cutoffs disagreed on macOS. At `403d624` all 45 and three median checks
passed. The [two-build test](../../tests/contract/offset_upgrade.py)
also verified the old export, three new values, a fresh replay and
keyboard review at a width of 320 pixels.

## Read a tail below the normal binary64 range

Try standard normal survival at 40 and 40.0000001. Both direct
probabilities fall below the normal binary64 range. Rounding the natural
logarithms to seven significant digits shows −804.6084 for both. In
[the browser test](../../tests/contract/digits_browser.py), the first
value is compared to an R calculation. The difference is also checked
using the normal tail bound. For a positive argument x the magnitude of
the derivative of the log survival function is the ratio of density to
survival. It lies between x and x + 1/x. Integrating these bounds across
the two inputs gives a drop slightly larger than 0.000004.

The result table now displays the stored logarithms at round-trip
precision. It does the same when an [association test](centering.md#beyond-a-finite-squared-statistic)
has no representable test statistic or ordinary p-value. A logarithm of
a small positive number is distinct from an exact boundary zero. Extra
printed digits describe the numerical result. They cannot improve the
precision of the original observations.

## Small degrees of freedom

For F with degrees of freedom 2a and 2b, transform x to z = ax/(ax+b).
The regularized incomplete beta integral gives the CDF. When x is
extreme and z is interior, evaluate the appropriate beta tail directly
on the smaller argument. For tiny z use logarithms to keep its value.
If a is small, subtracting the logs of a and its reciprocal in the
normalizing factor can erase the tail. A similar issue affects the
chi-square integral with a equal to half the degrees of freedom.

The [scaled calculation](../../workers/scaled.py) uses the gamma recurrence
and a [log gamma series](https://dlmf.nist.gov/5.7.E3) through fourth
order for a ≤ 2⁻¹⁰. It uses
[polygamma differences](https://dlmf.nist.gov/5.15) for log(a B(a,b)).
The bound on the next term divided by a is below 2e−13. A very small
cutoff must recover its log probability. With tiny shape it must also
match the predicted log cutoff to within 1e−10. A CDF alone can round
to one for quite different positive cutoffs.

### Independent comparisons

* [Decimal integrals](../../tests/science/shape_limits.py) with two
  different recurrence lengths give 335 reference probabilities.
  Reversing F and taking the reciprocal of the input gives 615 checks.
  For b = 1 the CDF is zᵃ. For b = 2 it is zᵃ(1+a−az). These identities
  also check 84 interior beta arguments independently.
* [Bisection of the integrals](../../tests/science/shape_inverses.py)
  gives 60 positive cutoffs. A fixed 80 steps left an ambiguous bracket
  during reference preparation. No comparison used that attempt.
  The committed reference requires both limits to round identically
  and a second recurrence to straddle the probability. Both generations
  of that table gave SHA-256
  `32ab004180ebd9e3772d43159395fbe664f2af2adce27713627546da921c36f9`.
* The [R 4.6.2 script](../../tests/science/small_shapes.R) produced the same
  [table](../../tests/science/small_shapes.tsv) twice on Linux arm64.
  Direct `pf` and `pchisq` calls missed 35 comparisons, all for F
  at x = 2⁻¹⁰²³ or the reciprocal. R issued five underflow warnings.
  For example, with 2 and 2⁻²⁴ degrees of freedom at x = 2¹⁰²³,
  `pf` gave 1. The closed form gives 0.000021648716395710823.
  The script separately integrates the change of the log gamma
  function via its derivative. That check agrees with the decimal
  reference at every affected point. The direct-call diagnostic
  remains a failure. Do not use those 35 calls as reference values.
* At `75c6f78`, 380 probability comparisons and 36 inverse comparisons
  were unavailable because a batch was refused. Eight more probabilities
  and nine cutoffs missed the stricter relative comparison. All 84
  interior cases were unavailable. The absolute plus relative tolerance
  is 1e−12 + 1e−10 times the absolute target. These cases also require
  relative error below 1e−10 and a log difference no greater than
  1e−6 for small probabilities.
* At `403d624` on macOS arm64, all 615 probabilities, 84 interior
  checks and 60 inverse comparisons met their respective bounds.
  The separate 463 scale checks also passed. The 35 direct R
  disagreements above remain visible for review.

## Reproduce

Use [maintainer setup](../maintenance/implementation.md) and an isolated
copy of the earlier executable for `previous`. The R command uses the
separately pinned local image. The last diagnostic deliberately returns
a nonzero status on a direct R disagreement.

```sh
python3 -IB tests/science/reference_normal_offsets.py | cmp - tests/science/normal_offsets.json
python3 -IB tests/science/shape_limits.py | cmp - tests/science/shape_limits.json
python3 -IB tests/science/shape_inverses.py | cmp - tests/science/shape_inverses.json
sh tests/science/reference.sh shapes | cmp - tests/science/small_shapes.tsv
python3 -IB tests/science/check_shapes.py
python3 tests/contract/small_shapes.py "$exe"
python3 tests/contract/normal_offsets.py "$exe"
python3 tests/contract/offset_upgrade.py "$previous" "$exe"
python3 -IB tests/science/check_shapes.py --diagnose
```

## Review a distribution transfer

If a saved transfer says **within tolerance** and the study history
asks you to **Review the original transfer**, keep the old receipt.
Open **Replay** and supply the original trusted bundle and independent
digest. Repeat the comparison with matching authorized source bytes.
**Replay here** compares the saved local calculation with another
one. It cannot establish that a result received from another lab
agreed with that calculation.

An earlier comparator applied continuous measurement tolerances to all
calculator outputs. Two cases demonstrate why the operation matters.

* With a Poisson mean of 10,000,000,000, a one-count error fits inside
  the usual relative bound. The median is exactly 10,000,000,000.
  The [median bounds, page 4](https://arxiv.org/pdf/2103.08846#page=4)
  put it between the mean minus ln(2) and the mean plus 1/3. That
  leaves only one integer. For 99 fair binomial trials symmetry puts
  the first cumulative probability of 1/2 at 49 successes. Even the
  next binary64 value above 49 is an invalid count.
* For 80 fair binomial trials, one of 2⁸⁰ equally likely sequences has
  zero successes. Doubling its probability changes the value by far
  less than 10⁻¹². The change on the natural log scale is ln(2), far
  above the allowed 10⁻⁶.

Use `count_replay` to alter the reference at row 1 and at row 41,
beyond the estimates preview. It rebuilds the evidence, including
the full diagnostic file, byte lengths and checksums. It also doubles
the probability at row 41 while leaving its accompanying log unchanged.
All five changes must produce **different**. The [comparison](../../internal/verification/compare.go)
takes the output type from the validated recipe. Continuous densities
can exceed one and keep the ordinary rule.

To exercise an upgrade, use a separate, trusted build of `403d624` as
`previous`. Keep that executable confined to a disposable synthetic
library. The [upgrade test](../../tests/contract/count_review_upgrade.py)
requires the browser test dependencies. It preserves the old verdict,
checks the review warning and submits the original change to the new
comparator.

```sh
python3 tests/contract/count_replay.py "$exe"
python3 tests/contract/count_review_upgrade.py "$previous" "$exe"
go test ./internal/verification ./internal/runner ./internal/api
```
