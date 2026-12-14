# Scientific verification · v1

**Inputs** are synthetic observations or explicitly permitted public standards,
published definitions and the versioned method contract. **Writes** by the
independent verifier stay in a fresh reference directory. Keep production
kernels, frozen fixtures and release decisions separate.

## Validate a method

1. State the estimand, units, experimental unit, dependence, direction,
   assignment, eligible records, degrees of freedom, variance choice,
   missingness and family. State when estimates or intervals are undefined.
   Select a hand derivation and an independent implementation with an
   independently parsed input. Identify shared numerical libraries.
2. Freeze full-precision expectations and [tolerances](../methods/verification.md)
   before starting the kernel. Include a small known example, a degenerate
   counterexample, a changed final row and a scale or permutation check.
3. Add a versioned descriptor, allowed options, resource estimate and design
   checks. Keep invalid methods unavailable in both the browser and REST.
   Preserve input identities, diagnostic vectors, warnings and failures.
4. Compare unrounded values, denominators, direction, units, eligibility masks
   and definedness. Repeat in a fresh library on each target. Use a new
   version and comparison note for a numerical or eligibility change.

With the build environment from [implementation](implementation.md), run
these checks against the fixed references. The last diagnostic currently
reports a known discrepancy and exits with a failure.

```sh
python3 tests/science/independent.py
python3 tests/science/legacy.py | cmp - testdata/legacy.json
python3 tests/science/range_reference.py | cmp - tests/science/range.json
python3 tests/science/range_reference.py --unequal | cmp - tests/science/range-unequal.json
LC_STRD=build/standards python3 tests/contract/models.py "$exe"
python3 tests/contract/comparisons.py "$exe"
python3 -IB tests/science/tiny.py
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/science/ordering.py
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/maintenance/odds_fault.py
python3 tests/contract/rare_events.py "$exe"
python3 tests/contract/subnormal.py "$exe"
python3 -IB tests/science/centred_checks.py
python3 -IB tests/science/reference_unit_scale.py
python3 -IB tests/science/fit_scales.py
python3 tests/contract/regression_scale.py "$exe"
python3 tests/contract/unit_scale.py "$exe"
python3 tests/contract/centres.py "$exe"
python3 tests/contract/nearly_affine.py "$exe"
python3 tests/contract/contrast_bounds.py "$exe"
python3 -IB tests/science/reference_order_statistics.py | cmp - testdata/order-statistics.json
python3 -IB tests/science/order_limits.py | cmp - testdata/order-limits.json
python3 -IB tests/science/check_order_statistics.py
python3 tests/contract/order_statistics.py "$exe"
python3 -IB tests/science/family_tails.py | cmp - testdata/family-tails.json
OPENBLAS_NUM_THREADS=1 "build/$target/python/bin/python3" -IB tests/science/check_adjustments.py
python3 tests/contract/family_probabilities.py "$exe"
python3 tests/contract/family_replay.py "$exe"
python3 tests/contract/digits_browser.py "$exe"
python3 -IB tests/science/continuous.py
python3 -IB tests/science/scaled_limits.py
python3 tests/contract/scaled_inputs.py "$exe"
python3 tests/contract/tiny_f.py "$exe"
python3 tests/contract/small_shapes.py "$exe"
python3 tests/contract/normal_offsets.py "$exe"
python3 tests/contract/inversion.py "$exe"
python3 tests/contract/tiny_t.py "$exe"
python3 tests/contract/wide_t.py "$exe"
"build/$target/python/bin/python3" -IB tests/maintenance/student_fault.py
python3 -IB tests/science/quantile_reference.py
python3 -IB tests/science/count_bounds.py
python3 tests/contract/quantiles.py "$exe"
python3 tests/contract/count_limits.py "$exe"
python3 tests/contract/binary_edges.py "$exe"
python3 tests/contract/width.py "$exe"
"build/$target/python/bin/python3" -IB tests/science/range_check.py
python3 -IB tests/science/extrema_targets.py
OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1 OMP_NUM_THREADS=1 \
    "build/$target/python/bin/python3" -IB tests/science/extrema.py
"build/$target/python/bin/python3" -IB tests/science/posthoc.py
```

To regenerate independent R evidence, first verify and acquire the image
pinned in `tests/science/reference.sh` on a permitted host. Then run
`sh tests/science/reference.sh > build/observed-r.tsv` with the isolated
container and compare to `tests/science/reference.tsv`. Do not overwrite
the reference. Record the exact R build and platform.

For larger families, rare probabilities and the difference between
CDF and inversion error, run the [finite degrees of freedom checks](../methods/discrepancies.md#finite-degrees-of-freedom-and-rare-contrasts).
Record the outcome of the separate diagnostic even when it fails.

## Reproduce a disputed result

For [cancelled contrasts and near-perfect associations](../methods/centering.md),
check both source orders. Use a separate copy of each prior binary and
compare the archived export before and after requesting a reviewed run.

Obtain authorization for the result and inputs. Work offline on a copy.
Verify the checksum list against a separately trusted digest. Use the original
runtime if available. Start a new empty library, import only authorized bytes
and review the receipt before fresh replay. If the receipt lacks inputs,
record the missing dependency. Do not substitute a newer dataset.

Compare the first difference in source bytes, typed schema, preparation,
selection and used masks, method and options, environment, estimates and
diagnostics. Inspect point identities and units before interpreting a delta.
Use the two motion runs in `python3 tests/contract/motion.py "$exe"` as a
synthetic control. Record 5 changes the response from 8 to 9 metres, the
slope from 2 to 2.2 m/s and leaves the selected population unchanged.

**Stop** affected methods on disagreement or false equality. Keep the
original evidence, include the failed branch in the review and link any
replacement run to its predecessor. **Handoff** the expected and observed
unrounded vectors, digests, independent reasoning, residual checks and
remaining design questions to a qualified person other than the author.
