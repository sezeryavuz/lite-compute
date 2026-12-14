# Compatibility before the first release

| Layer | Identifier | How to interpret a change |
| --- | --- | --- |
| Build | Git revision and executable SHA-256 | Verify the build independently. Executables are specific to the platform |
| REST | `/api/v1` | Send documented request members only. Read required fields, allow additive response fields and reject an unknown major |
| Transfer | `litecompute@1` | Verify original byte lengths, checksums and graph before accepting data. No previous major has shipped |
| Storage | SQLite user version 2, verified physical schema and ordered migration checksums | Refuse unknown schemas and mismatched checksums. Upgrade only after a verified backup |
| Exact computation | `csv@1.0.0`, `ols1@1.0.0`, `summary@1.0.0` | Fixed grammar, integer scale and rational conventions. Compare every exact digest |
| Typed interpretation and preparation | `table.quality.implementation` | Content version of the parser or transformation. The source graph carries that digest with each input |
| Method | Versioned recipe ID and `implementation` from the method catalogue | The recipe selects the statistical contract. The digest pins a specific numerical implementation |
| Environment | `environment.json` | Compare architecture, runtime, libraries, time convention, thread settings and tolerances separately |

## Verify a content version

For each typed stage, hash the exact files named in the
[stage inventory](../../internal/runner/implementation.go), using SHA-256.
Create a compact UTF-8 JSON object mapping basenames to lowercase hex
digests, sorted by basename. Include `runtime.lock.json`. Hash that
serialization with SHA-256. The worker source bytes used at execution
must match the embedded copies. Stage hashes support comparison. A
trusted origin and independent checksums are still needed for authenticity.

New typed runs record all three versions under `environment.implementations`.
A changed reader affects `parser`. A change to preparation affects
`transform`. A numerical implementation change affects `method` even if
the published recipe ID stays the same. Any of those changes prevents
an exact replay verdict. A code edit can produce this conservative result
even if it has no effect on the estimate. The measured values and other
comparison layers remain inspectable.

Earlier development records without these fields retain their original
digest rules. Replaying old data rebuilds from source and records
`recomputedInputs` when the installed implementation differs. The original
run and any prior export remain unchanged. Use a trusted archive of the
earlier build in a separate library for a historical reproduction. Never
load implementation code from an export.

## Reader support for acquisition evidence

A `litecompute@1` export can carry [optional file
receipts](../api.md#include-a-provider-file-receipt) in the manifest.
The default remains off. Earlier strict readers will refuse the extra
field. Ask the sender for a fresh export with this choice off and
verify its new digest. Editing out fields breaks the checksum chain.
No data import or outside lookup is needed to read a receipt-only export.

## Comparison notes

* For a [direct copy or timestamp conversion](../api.md#reviewing-copied-fields-and-time-offsets),
  inspect the original records before reuse. From `5cd8243` to `06b8831`
  the 13-file preparation digest changed from
  `2918b37c4a6823c1ac7f8c8e28ccd57e7a40c6a645528b0743a79c3494622d60`
  to `457fa126e7f08130da7b8f999be32590ef17ff88b682df977a3ddac39ffd802b`.
  The parser and analysis digests remained identical. The four affected
  preparations in the [upgrade trial](../../tests/contract/annotation_upgrade.py)
  remained available for inspection. The corrected version kept the same
  typed values and restored the missing reasons and written offsets.
  Motion and Factorial kept 27 of 27 calculation hashes. Assay changed
  only `transform`. A repeat on the new build matched all three. The
  22,033,924-byte backup restored with the later withdrawal in effect.

* The [visit comparison](../api.md#follow-a-visit-after-reordering)
  changes a shared worker file. The reader, preparation and analysis
  digests all change, even though the statistical formulas stay the same.
  See [the two-build check](#replaying-across-the-visit-comparison-update).

* Review [very small adjusted probabilities](design.md#log-adjustments-by-hypothesis)
  from `bh@1.0.0`. Recheck the complete family with `bh@1.0.1`. The
  implementation retains adjustments below the normal binary64 range
  on the log scale. The new analysis digest is
  `c3871ea493b91466619cd0a4f01c5664d8b967ef77fab91725fc64dcc5da00b1`. Compared
  with the quartile correction below, the reader and preparation
  versions stay fixed. Motion keeps its calculation layers. For Assay
  and Factorial only `method` changes outside the environment.

* For `describe` through 1.0.1 and earlier grouped order statistics,
  [review the quartiles](translation.md#quartiles-with-distant-observations)
  and each record at a fence. Use `describe@1.0.2` for a new analysis.
  For prepared tables check [`reviewSpread`](../api.md#reviewing-grouped-spread)
  before reuse. Rebuild an affected table from the original measurements.
  At `9b60b27` the 21-file analysis digest was
  `8f59f1290741ebf7c3842c2361cba038a480a84c272556d029eab65f3786653b`.
  The 13-file preparation digest changed from
  `7642889fe307272761b55e9e2bcbee80424fc115feb8df452ba8fdcfd7d79961`
  to `0de8d9afcc5d5a8ab0413add9c3ce3866e13ca8a35508faba25f10c3d77da2e8`.
  The nine-file reader is unchanged. For Motion the 27 calculation
  layers are unchanged. For Assay the changed layers are `transform`
  and `method`. For Factorial only `method` changes. Check
  [these bindings](../../tests/performance/study_identity.py) separately
  from the environment.

* Review endpoint values from `spearman@1.0.0` against the
  [rank order](ranks.md#when-one-rank-changes). `spearman@1.0.1`
  counts exact rank differences and warns when an imperfect association
  rounds to 1 or −1. It also shares the integer rank calculation with
  Kruskal–Wallis. The analysis digest changed from the one below to
  `47889f8a52095e883b89b2eb3c352c502af1a835da0fd4bf6676e32b2c52e657`.
  Reopen the saved receipt before choosing a new calculation.

* For `kruskal@1.0.0` review [nearly balanced groups and extensive
  ties](ranks.md#nearly-equal-rank-sums). `kruskal@1.0.1` computes the
  statistic from centred pooled midranks. The older run remains
  inspectable and exportable within its original rights. Replaying or
  submitting the retired recipe stops. Confirm the sampling design
  again before using the replacement. At `a1b68fc` the analysis source digest was
  `a9319c8a13c2b9792f9e73dbffa72351bff70f594cc9f3e18ebc1092fbaf2343`.
  The reader and preparation digests stay the same. For other typed
  procedures the method layer can differ even if the estimates match.

* Review earlier [floating-point levels](population.md#which-zero-counts)
  on runs missing `numericLevels` or using an unrecognized rule. The
  `equal-zero@1` implementation counts both signs of numeric zero
  together. A saved receipt can lack the counts needed to tell whether
  the result was affected. See the [API guidance](../api.md#reviewing-floating-point-levels).
  Analysis changed from `0e099e10b2eb5d09f2272f69f6211b403ba111a62d5da2457982f2820ef86400`
  to `8452257a55c7361969262be7f50bf261ed7b4448fd04d7d1190c1cae670f86c4`. The
  [independent identity check](../../tests/performance/study_identity.py)
  keeps the reader and preparation versions fixed for this change.
* [Sampling keys](population.md#present-text-and-unknown-identities) in
  `profile@1.0.0` could conflate repeated blank fields with a named
  participant. Use `profile@1.0.1`. Check `reviewSampling` on earlier
  keyed analyses before interpreting them. New analyses record
  `samplingKeys: nonblank@1` in their environment. The REST
  `StoredRecipe` schema admits retired versions for reading records
  and inspecting transfers. Only the current version of an available
  method can start a calculation. The [upgrade check](../../tests/contract/key_names_upgrade.py)
  retains the original answer and tests the replacement.
* [Joins and pivots](../api.md#matching-records-across-files-and-visits)
  before the complete key checks need careful review. A flagged preparation
  and its descendants remain inspectable. Follow [the two-version exercise](../../tests/contract/matching_upgrade.py)
  to check the earlier match, an issued download, a clean replacement
  and the effect of withdrawal.

* [Shared unit labels](units.md#two-measurements-share-one-unit-column)
  require review when an old conversion could replace a label still
  needed for another measurement. Conversion steps from 1.3.0 record
  whether a label column describes the input or the target. A warning
  on a historical result also applies to later uses of that preparation.
  Keep the original evidence and rebuild from the input observations.

* [Distribution transfers](precision.md#review-a-distribution-transfer)
  recorded without the new count and probability rules can require
  another comparison. Check the original reference, including all
  diagnostics, even if the two local answers agree.
* [Mean contrasts, Pearson, covariance and one-way tests](centering.md) need
  review after cancellation, large group separation, rescaling or a
  near-perfect association. The version table lists all nine procedures.
* [Coefficient, Pearson and ANOVA log probabilities](log-tests.md)
  can lose precision near underflow. All five retain the corrections for
  very small tails. [Pearson 1.0.4](centering.md#beyond-a-finite-squared-statistic)
  also reports the log probability when squaring t would overflow.
* [Units and interval quantities](units.md#exact-tables) need review on
  historical data. A slope with a compound predictor can have an ambiguous
  denominator in an earlier build. Exact values and source bytes survive.
  Recomputing a corrected label changes the estimates digest. Inspect older
  absolute temperature sums and reimport any mixed-unit table before use.
* [Rank and Fisher 1.0.1](small-probabilities.md) preserve small log
  probabilities and compare exact integer weights for Fisher. The 1.0.0
  contracts are retired. Recheck old small probabilities before reuse.
* [Distribution 1.0.5](precision.md) resolves some previously unavailable
  small-shape probabilities and cutoffs. Near cancellation a translated
  normal quantile can change sign. Keep earlier versions through 1.0.4
  and compare the input probabilities and scale before recalculating.
* [Distribution 1.0.4](distributions.md#extreme-f-chi-square-and-normal-values)
  checks extreme F and chi-square cutoffs, tails and densities. A normal
  calculation can now retain a finite result when an intermediate quantity
  would overflow. Review any such results through version 1.0.3.
  [Distribution 1.0.3](distributions.md#extreme-student-cutoffs) corrected
  Student cutoffs that could coincide for distinct small probabilities,
  along with missing tails and densities for large inputs. It retains
  the [integer cutoff checks](distributions.md#integer-cutoffs) added in
  1.0.2 and the log tails in 1.0.1. All four older versions are retired.
* The typed float reader accepts reviewed subnormal values such as `5e-324`.
  The [reader check](../../tests/contract/binary_edges.py) covers both signs,
  all finite exponent fields, out-of-range inputs and loss of distinctions.
  A fresh replay of an older typed input can identify the parser as the
  first difference even if the new reader produces identical numbers.
* [Large baselines and cancellation](translation.md) affect historical
  spread, association, comparison, ANOVA, dot product and regression
  calculations. The regression and HC3 contracts at 1.0.4 also check
  [extreme measurement units](regression-units.md) and retain the
  [earlier solver corrections](factorial.md). Review every
  affected prepared table and run before reuse.
* Typed interpretation now preserves reviewed missingness reasons and
  source offsets, checks UTC at microsecond precision and refuses
  collapsed binary64 values. Some previously accepted input needs review.
* Preparation 1.1 records scale factors and offsets, corrects compound
  dimensions, retains field-level missingness and blocks ambiguous
  temperature arithmetic. Spreads and differences use interval units.
  Recheck the meaning of affected estimates before comparing builds.

* Grouped calculations use reviewed binary64 inputs before interpolation
  so fixed-scale columns can produce intermediate quantiles and deviations.
  Means, sums and variance use exact integer accumulation on those inputs.
  The last bits can differ from the prior Welford and database reductions.
  See [the independent checks](verification.md#grouped-calculations).

The [independent test](../../tests/contract/stages.py) recomputes the stage
versions and changes each in turn. The [two-build trial](../../tests/contract/upgrade.py)
checks preservation of saved runs and the first changed layer across
a specific development transition.

## Replaying across the visit comparison update

These stage digests follow directly from the reviewed worker bytes at
`18bbfb5` and `cdc2909`. The [independent calculation](../../tests/performance/study_identity.py)
preserves previous versions and rejects a stale component in any stage.

| Stage | Earlier SHA-256 | Updated SHA-256 |
| --- | --- | --- |
| parser | `03ec553f6b17a8009e4f3470c4cc60d2c71443823fa64121ccd4468c24b1fb9d` | `ab21982c0118e22d5db2cd32828b37e5483f46749029d0cc63d61e241aa3662a` |
| transform | `0de8d9afcc5d5a8ab0413add9c3ce3866e13ca8a35508faba25f10c3d77da2e8` | `8e7e90b82209eafa1c8406b326d7e29a86a82896970751888ded22648b83eec6` |
| analysis | `c3871ea493b91466619cd0a4f01c5664d8b967ef77fab91725fc64dcc5da00b1` | `adf1d2521f42477a4dca1ac15a4f7ea6e36664350bc3e934858c567d053fdb2f` |

Build each revision in a separate checkout and assign its executable to
`old` or `new`. Use the test driver at `d7de332` with the
[development tools](../maintenance/implementation.md).

```sh
python3 -IB tests/performance/study_identity.py
python3 -B tests/contract/visits_upgrade.py "$old" "$new"
```

On macOS arm64, the test checked all 27 expected hashes for Motion,
Assay and Factorial under each build. It also checked the exact set of
changed hashes for both paired runs. The estimates, diagnostics,
selections and exclusions agreed.

| Study | Unchanged calculation hashes | Differences in comparison order |
| --- | ---: | --- |
| Motion | 27 | environment |
| Assay | 24 | parser, transform, method, environment |
| Factorial | 25 | parser, method, environment |
| Both paired runs | 25 each | parser, method, environment |

The environment is recorded separately from the 27 calculation hashes.
Motion reported an exact calculation with a changed environment. The
other four reported a difference. A second replay under the same build
matched exactly. The earlier paired versions and exports remained
unchanged. Both executables verified 22,001,756 bytes in the same
local snapshot. Restoring to a new directory with current controls
reproduced all five studies on the prior build and kept a subsequent
withdrawal in force. This small synthetic library used format 2 before
and after the update.
