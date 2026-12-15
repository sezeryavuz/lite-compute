# Changelog

## Unreleased

* [Run the same studies in a managed Linux container](docs/operations/managed.md). The optional profile adds a paired HTTPS connection, a loopback browser tunnel and an isolated restore check. Local installs and strict Docker retain their original defaults.

* [Connect a scoped CLI or MCP client](docs/connect.md). Check reader availability, review a recipe, run and cancel jobs, inspect permitted results and replay them over loopback or an authenticated HTTPS API. Owner settings now support expiring request, job and upload budgets.

* [See why a fitted observation was flagged](docs/api.md#inspect-a-possible-recording-error). The diagnostic table distinguishes high leverage, Cook’s distance and both together. Scans and pages check each displayed decision at its stored precision.

* [Preserve missing reasons and written time offsets](docs/api.md#reviewing-copied-fields-and-time-offsets) on direct field copies and conversions to timestamps. Earlier recipes without the field rule remain available for inspection. Rebuild affected versions from the originals before reuse.

* [Inspect one record by field](docs/api.md#trace-observations). Search by field name, ID or unit. Check source offsets, missing reasons and shortened values. A joined record keeps its source selection after a lookup.

* [Read small decimals](docs/methods/interpretation.md#check-a-small-decimal-after-import) at the reviewed scale. This fixes a 503 error on saved observations and changed cells. General-table replays report new implementation identifiers.

* [Trace a fitted point](docs/api.md#read-a-diagnostic-page) to its saved observation and return by keyboard. Diagnostic pages check the run, version and source digest. The original API response remains available.

* Read group labels with visible line endings. Diagnostic plots separate groups when normal scores depend on the group. The diagnostic table keeps units with each observation on narrow screens.

* [Review public files](docs/operations/providers.md) only when the browser can verify the returned file list and effective limits. An ambiguous search page or a late reply after disconnect cannot start a transfer. You can still disconnect and refresh usage offline.

* [Find a saved acquisition](docs/api.md#find-a-saved-acquisition) by its Zenodo record number or full file key. Inspect the evidence offline even after a lost response. The record filter distinguishes a frozen transfer from an identical local copy.

* [Choose whether to include file receipts](docs/operations/providers.md#review-and-share-a-file-receipt) in a recipe or full export. This defaults to off. Stored receipts now require catalogue access in addition to data access. Review existing grants before sharing.

* Confirm file acquisition again after editing processing rights. The browser checks the selected record, version, file and permissions before a transfer or import. A late reply cannot replace a newer review.

* [Recover an accepted calculation](docs/api.md#recover-a-submitted-calculation) from **Inspect jobs**. Recheck or cancel pending work, open a saved result or review a stopped analysis. The browser verifies job and result identities before showing an answer.

* Reopen an unfinished draft only when its source and parent agree with the selected entry. [Retry a version page](docs/api.md#resume-or-cancel-an-import) without leaving the study.

* [Check the statistical runtime](docs/operations/local.md#verify-a-numerical-installation) during installation. Run `./litecompute probe --numerics` to repeat the built-in seven-row calculation without a library. The probe rejects unknown options and filenames.

* See both methods and their inclusion counts before comparing saved runs. Run history keeps your latest version filter when an earlier response arrives late.

* Inspect a finished result even if a comparison is busy. [Retry the comparison](docs/api.md#account-for-a-changed-measurement) from **Compare runs**. A late reply can no longer replace a later choice.

* [Find changed evaluations](docs/methods/distributions.md#which-inputs-changed-the-answer) beyond the first 40 answers. Compare positions before filtering, including exact boundary zeros and positive tails on the log scale.

* [Follow a corrected visit](docs/api.md#follow-a-visit-after-reordering) in a paired study. Review whether both files have exact and unique unit and visit identifiers. Opening saved results leaves the reference choice to the reader.

* [Read exact summary differences](docs/api.md#compare-two-exact-summaries) as decimals or fractions. A one-millionth edit across 1,000 measurements remains visible in the mean.

* [Compare independent groups](docs/api.md#compare-three-groups-after-a-correction) after a measurement change. Inspect the common group labels, rank tie correction and marginal mean intervals. Review Welch and classical one-way ANOVA on the same records with fresh design confirmations.

* [Review a tie, a zero or a changed reference](docs/api.md#when-an-exact-test-becomes-unavailable). See when an estimate stays fixed but a test becomes unavailable, compare trimmed group sizes and check mean difference intervals separately from standardized effects.

* [Trace one measurement across a covariance or correlation matrix](docs/api.md#compare-associations-after-one-correction). Compare complete records, units, tied ranks and the uncertainty available for a single Pearson coefficient.

* [Compare counts by group and outcome](docs/api.md#compare-counts-and-outcomes). See which denominators changed and whether a category was absent. Earlier comparisons could describe a Fisher odds ratio as unchanged after its other outcome changed. Check both labels before interpreting the comparison.

* [Search and page through full count tables](docs/methods/population.md#inspect-a-long-result), retained missing patterns and Pearson residuals. Import now shows the active column limit and returns `WIDTH` when a known schema exceeds it.

* Compare [group sizes, quartiles and outlier counts](docs/api.md#one-changed-temperature) across two runs. For a [family of tests](docs/api.md#one-changed-test), see which adjustments changed even when the original input stayed the same. The browser keeps the declared order and flags incompatible choices.

* Read [very small Benjamini–Hochberg adjustments](docs/methods/design.md#log-adjustments-by-hypothesis) on the natural log scale. Version 1.0.0 could lose precision before the logarithm. Review the complete family and repeat with 1.0.1. API clients should [handle both representations](docs/api.md#read-an-adjusted-family).

* Use [unrounded quartiles](docs/methods/translation.md#quartiles-with-distant-observations) to compute spread and flag observations. Descriptive analysis through 1.0.1 could flag an observation on a fence. Review the saved run and repeat it with 1.0.2. [Rebuild affected grouped tables](docs/api.md#reviewing-grouped-spread) from the measurements before using them again.

* [Recover from an interrupted archive transfer](docs/operations/local.md#if-an-archive-download-stops) during installation. A specific receive timeout during TLS setup allows one fresh attempt. A certificate or digest failure still stops the build.

* [Count differing ranks](docs/methods/ranks.md#when-one-rank-changes) even when the Spearman coefficient rounds to 1 or −1. Version 1.0.1 flags imperfect association at either endpoint. Version 1.0.0 could display the rounded value without warning.

* Use [centred ranks](docs/methods/ranks.md#nearly-equal-rank-sums) in Kruskal–Wallis 1.0.1. Version 1.0.0 could lose a small difference or amplify a numerical error when many observations had the same value. Review the earlier receipt and inspect each group before interpreting a new p-value.

* [Check a local package](docs/operations/local.md#check-a-transferred-candidate-before-extraction) against an independent checksum before unpacking. The offline reader verifies the archive, dependency inventory and unsigned build record.

* [Inspect service memory and storage](docs/operations/hosting.md#local-service-measurements) across six study sizes and two recovery exercises. New large spill reports require one warm-up and 30 timed observations.

* Compare [standard errors and intervals](docs/api.md#compare-two-variance-choices) for the same fitted coefficients under classical and HC3 covariance. Check the uncertainty under Welch and pooled variance assumptions on the same observations. The first switch keeps the measurements and filters, then asks for a fresh review. Returning to a method restores its own edits.

* Inspect a [single coefficient interval](docs/methods/regression-units.md#read-one-coefficient) at its own scale. The plot separates different units and shows full precision on request. All of these controls use the saved result.

* Group [both signs of numeric zero](docs/methods/population.md#which-zero-counts) together. Earlier floating-point groups and outcomes could produce a spurious contrast or count too few events. Review those results before reuse. Text labels remain distinct.

* Keep [quoted line breaks](docs/methods/interpretation.md#when-two-labels-look-the-same) in the first record. Earlier versions could inspect the value and then stop during validation. Try the unmodified source again. Replays of older general tables can identify a [reader change](docs/evidence/exchange.md#quoted-text-across-a-reader-update). Exact decimal CSV is unchanged.

* Check [selection thresholds](docs/methods/population.md#a-threshold-between-two-stored-values) before running. An earlier binary64 analysis could change the filter limit and use a different set of records from a prepared table. Affected results remain available for inspection. New exports and replays stop for review.
* Keep controls and restore destinations outside the source and recheck free blocks during maintenance. An earlier controls export could consume a [protected disk block](docs/evidence/reserve.md). An earlier nested restore could change its input snapshot.

* Protect files [between writing and catalogue attachment](docs/operations/local.md#check-an-interrupted-library), including provider files waiting for inspection. In earlier builds a long pause or forward clock jump could make cleanup remove an active file and leave a broken reference.

* Protect [synthetic session tokens](docs/operations/providers.md#check-the-simulated-credential-boundary) with a fresh in-memory key per grant. The simulated test rejects altered records before sending. Live guest access stays keyless and persistence remains disabled.

* Check the [basis for a comparison](docs/methods/interpretation.md#which-fields-identify-the-same-observation). Earlier comparisons could match blank or rounded keys. Uncertain cases now show the positions compared and explain why a match cannot be established.

* Verify [record matching](docs/api.md#matching-records-across-files-and-visits) before using an earlier join or pivot. New checks stop matches on blank identifiers, mixed units and values with a history of binary rounding. Some prior preparations remain available for inspection only.
* Inspect [blank sampling keys](docs/methods/population.md#present-text-and-unknown-identities) in older studies. Profile 1.0.1 separates unidentified records from duplicates. A selected blank key stops inference even if the response would later be excluded. Historical estimates stay visible with a review notice.

* Recheck [local import confirmation](docs/api.md#resume-or-cancel-an-import) after file, reader or permission edits. Earlier builds could send the previously selected file to the library while an edited form was visible. Check unfinished imports before retrying.

* Check [replay differences](docs/api.md#verify-locally-or-transfer) at full precision. Compare the environment checksums even when estimates agree. Linux statistical runs now record recognized OpenBLAS targets for each calculation.

* Review [shared unit labels](docs/methods/units.md#two-measurements-share-one-unit-column) before reusing older preparations. Converting one field could change the interpretation of a second field. Rebuild an affected version from the original source. The service preserves its stored evidence and withholds new calculations and exports.

* [Compare distinct receipts](docs/api.md#compare-two-exact-line-receipts) with the standalone example. It verifies each numerical core independently and reports changes to units even when the numerical hashes match. The reader now rejects inconsistent slopes, R², units and totals even when the file checksum matches.
* [Find residual extremes and flags](docs/api.md#locate-unusual-fitted-rows) across a whole saved regression. Move from the overview to a diagnostic position and the corresponding record in its input version.

* Review [regression and HC3 through 1.0.3](docs/methods/regression-units.md) before relying on estimates in very large or small units. Version 1.0.4 uses reversible scaling and preserves the saved calculation for review.
* Compare [two fitted lines](docs/api.md#account-for-a-changed-measurement) across the predictor values they share. Inspect how a correction changes predictions as well as the slope.
* Recompute the numerical worker digest before accepting a result. Compare the installed files from a [disconnected Docker rebuild](docs/operations/hosting.md#rebuild-a-container-without-network-access).
* Download the [complete synthetic CSVs](README.md#save-the-example-files) before importing. Reject altered samples before offering example permissions.
* Withhold provider balances and block sends when installation usage cannot be verified. Conflicting restore records stop recovery. Local studies remain available when only provider accounting is affected.
* Compare every estimate and diagnostic in a [historical Apple silicon sample](docs/evidence/exchange.md#compare-a-later-build-with-apple-silicon) against new exports and the independent scientific checks.
* Recheck [earlier distribution transfers](docs/methods/precision.md#review-a-distribution-transfer) flagged in study history. Reject a changed discrete cutoff or a doubled tiny probability, including after the 40-row preview. Preserve each earlier verdict.
* Review [very small degrees of freedom and translated normal cutoffs](docs/methods/precision.md) from distribution 1.0.4 or earlier. Adjacent probabilities can give cutoffs with different signs. Version 1.0.5 checks the remaining precision after scaling.
* Reject unreviewed workers, linked files, altered notices and changed dependency locks during offline assembly. A conflicting repeat preserves the first candidate. Check [local runtime storage](docs/operations/local.md#choose-the-boundary) before startup.
* Synchronize each complete 32 MiB window during large Linux uploads and preserve the final integrity and durability checks.
* Recheck [extreme F, chi-square and normal values](docs/methods/distributions.md#extreme-f-chi-square-and-normal-values) from distribution 1.0.3 or earlier. Keep each original receipt and use the explicit review action for a new calculation.
* Respect overlapping provider limits and retry delays, including a pause received after a backup. Import the latest control record during recovery to preserve those restrictions.

* Review [Student t cutoffs](docs/methods/distributions.md#extreme-student-cutoffs), tails and densities from distribution 1.0.2 or earlier. Two small probabilities could return a single cutoff. Version 1.0.3 checks the smaller tail and keeps earlier results intact.
* Check the worker memory, query buffer, disk and time limit in the analysis preview. The large profile previously displayed a lower memory limit than the worker enforced.
* Review [mean contrasts, covariance, Pearson and one-way tests](docs/methods/centering.md) after upgrading. Earlier calculations could lose small differences, depend on row order or stop at an intermediate power. Earlier records stay readable.
* Show standardized differences and skewness alongside original-unit intervals. Distinguish adjacent probabilities. Position quartiles using offsets when the absolute values would round together.

* Review [binomial and Poisson cutoffs](docs/methods/distributions.md#integer-cutoffs)
  calculated before distribution 1.0.2. The new result shows the input
  probability and count with enough digits to distinguish adjacent values.
  Calculation stops if the cutoff cannot be resolved.
* Accept reviewed subnormal measurements in the typed float reader. Exact
  decimal and precision rules still apply.
* Keep pending provider preference changes separate from a defaults review.
  The owner sees whether another tab changed the limits during a save.

* Recalculate very small [regression, Pearson and ANOVA probabilities](docs/methods/log-tests.md)
  with the new method versions. Earlier results remain readable. Check
  the logarithm before interpreting an extreme probability.
* Retired `fisher@1.0.0`, `mann_whitney@1.0.0` and `signed_rank@1.0.0`.
  Check earlier [small probabilities](docs/methods/small-probabilities.md).
  The replacements compare exact Fisher weights, retain tiny log probabilities
  and reject invalid conditional odds.
* **Library format 2** adds private record memberships. Existing format 1
  development libraries require a [stopped migration](docs/maintenance/release.md#migrate-a-format-1-library).
  Rollback requires the matching prior binary and snapshot.
* Inspect full run selections, exclusions and incomplete records in
  source order. Check estimated work across all inputs before preparing a
  new version. Bound digests by canonical bytes as well as record count.

* Added an offline browser and REST workflow for versioned tables, explicit
  exclusions, methods, receipts and fresh replay.
* Added exact decimal summaries and regression, general typed tables,
  preparation graphs, design checks and numerical diagnostics. Two simultaneous
  comparison procedures remain on [hold](docs/methods/discrepancies.md).
* Pinned [implementation versions](docs/methods/compatibility.md) for
  typed readers, preparation and numerical methods. Added missingness
  reasons, fixed UTC conversion, protected binary64 distinctions and
  separate units for temperatures and temperature differences.
* Retired distribution 1.0.0 due to underflow in extreme probabilities.
  Version 1.0.1 reports [log tails and exact boundary zeros](docs/methods/distributions.md).
* Added owner-only provider settings with shared limits, local simulation,
  withdrawal and protected export review.
* Added isolated workers, verified runtime inputs, offline bundles, a
  non-root Docker build and a local replacement and recovery rehearsal.

There is no published binary, supported production service or signed release.
See [the evidence register](docs/acceptance.md) for the scope of each check.
