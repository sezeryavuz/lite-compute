# Current checks

Use this index to find a specific check and the revision it covered.
Each pass applies only to the named cases. A later commit needs its own
verification. The [experiment log](acceptance.md) retains earlier results,
including failures. This is an unsigned development build. Two post-hoc
procedures remain disabled. No public service was contacted to test
data discovery or hosted deployment.

Names without an extension refer to [contract scripts](../tests/contract).
Also see the [scientific references](../tests/science), [maintenance
checks](../tests/maintenance) and [resource trials](../tests/performance).
Run `python3 tests/maintenance/evidence.py` from a checkout with complete
history to verify the revision references and count outcomes.

## Study workflow

| Area | Revision | Status | Evidence |
| --- | --- | --- | --- |
| Motion and exact summaries | 960241c | passed | `motion` and `independent.py`. Both sets of rational values and all seven stable record positions. |
| Differences of exact summaries | 32982af | passed | [One billionth in a mean](api.md#compare-two-exact-summaries) checked on macOS arm64. Both directions at 320 and 1180 px. Changed denominator, unchanged selection result, incompatible unit and 19 refusals. Repeated 707 fitted positions and both Motion replays. |
| Exact Motion diagnostics | 316936e | passed | [Hand calculation](evidence/exchange.md#reading-a-new-comparison) at 5d8c3f1 against executable 6cb0e20 on macOS. Both five-row checksums, every leverage and residual and the original vectors. |
| Unit and interval labels | 28b1187 | passed | `temperature`, `temperature_upgrade` and `result_browser`. Grouped denominators, temperature differences and historical warnings after upgrade. |
| Correction explanations | edd4a21 | passed | `owner_browser`, `result_browser` and `differences`. Exact fractions, small shifts in floating-point estimates, stable estimates and edits outside the selection. |
| Comparing rows by key or position | aa1fcf7 | passed | `compare_keys` and `matching_browser` at 320 and 1180 px. [Exact matching](methods/interpretation.md#which-fields-identify-the-same-observation) across versions. Ambiguous keys use labelled positions. |
| Exact fitted comparison | 9e150b2 | passed | [Seven comparisons](api.md#account-for-a-changed-measurement) at 101 positions each using `line_browser`. Two paired browser paths and five boundaries. Keyboard tests at 320 px and desktop on macOS. |
| Locating unusual fitted rows | 4a08381 | passed | [Full diagnostic scan](api.md#locate-unusual-fitted-rows) on macOS. All 65 REST operations, selection gaps, ties, undefined distances, two stale responses and keyboard navigation to records 68 and 120000. |
| Assay and model comparisons | 1aa9fe1 | passed | `effects_browser` on macOS. One-record exclusion, variance and family changes, contrast reversal, converted units, exact repeat and changed final record. |
| Descriptive and family comparisons | 4295785 | passed | [Four studies](api.md#compare-grouped-measurements-and-adjusted-probabilities) with `summary_browser` on macOS arm64. Three in both directions at two widths. All 1,000 adjustments and one changed marginal interval at 320 px. 61 altered comparisons and three access refusals. |
| Exploratory exclusions | 68c20a7 | passed | `choices_browser` changed one selection and its [exploratory declaration](api.md#account-for-a-changed-measurement) by keyboard. Original test passed on retry after one timeout. |
| Visible precision | 9b60b27 | passed | `digits_browser` and `result_browser` on macOS. Quartile positions, [exact fences](methods/translation.md#interpolate-before-rounding), adjacent probabilities, log statistics, 28 result views and 45 retired method IDs. |
| Selection threshold precision | a14a4dd | passed | [Three-row comparison](methods/population.md#a-threshold-between-two-stored-values). Exact limits agree with preparation. Moved binary64 bounds refused across six comparisons and both ends of a range. Keyboard review at 320 and 1180 px. |
| Historical calculations | d4360f4 | passed | Seven numerical two-build checks, library upgrade and historical browser review on macOS. Pearson 1.0.4 has a separate comparison. |
| Earlier rounded thresholds | 2223e1e | passed | [Upgrade from ba396c7](methods/population.md#reproduce-the-discrepancy), tested by d040d34. Blocked the pending job and sharing, compared corrected rows, verified the changed reader, then exact replay before and after restart. |
| Review of earlier floating levels | 4a6847f | passed | [Upgrade from ba396c7](methods/population.md#which-zero-counts). An earlier exact replay and pending job required review. Restricted receipt, replay and sharing held. The new job recovered and the corrected result replayed exactly. |
| Calculator history | 403d624 | passed | Five historical browser and REST comparisons with 75c6f78, 4cfe54a, 08612c0, 184f487 and ea834f9. Explicit keyboard review of previous calculations and preserved exports. |
| Walkthrough images | 4ac8f15 | passed | [Updated Factorial view](assets/README.md) on macOS. Inspected the x interval for all 120,000 observations. Seven screenshots and four responsive hero variants checked with and without images. |
| Example downloads | 1aa9fe1 | passed | `samples_browser` downloaded Motion, corrected Motion, Assay and Factorial. Byte checks, six refusals and [keyboard use](../README.md#save-the-example-files) at 320 px. |
| Reader interpretations | 960241c | passed | `formats`, `interpretation`, `text_bounds`, `parquet_pages` and `partitions`. Five general readers. |
| Quoted line breaks | 5eea65c | passed | [Four readers](evidence/exchange.md#quoted-text-across-a-reader-update) preserved different line endings. Matching typed checksums, spans, filter and replay. From ba396c7 both upgrade paths disclosed the parser change. Restart and rollback passed. |
| Comparing text labels | 2223e1e | passed | [Keyboard comparison](methods/interpretation.md#when-two-labels-look-the-same). 320 and 1180 px. Copied exact text and preserved a multiline dictionary. One changed label moved the vector length from √29 to √30 m. |
| File and permission confirmation | 3f331f1 | passed | [Local import](api.md#resume-or-cancel-an-import) in Chromium on macOS. Thirteen changes across storage review, hashing and metadata creation stopped upload. A dispatched draft retained its parent without automatic inspection. |
| Declared column limit | b57c0ec | passed | `formats`, `reduced_limits`, `import_browser`, `validation` and `interface`. Refused 129 after a review of 128 and retained the ETag. Rechecked a single-column policy. |
| Switching studies during review | c54528e | passed | `navigation_browser`. Nine delayed responses preserved a new import. Five studies named Motion differed by permissions, units, recipe or bytes. Only the matching example offered the correction. |
| Binary input limits | 322808c | passed | `binary_edges` on macOS and Linux arm64. 2,055 values per text format and nine invalid cases, including rounding collisions. |
| Preparation and lineage | 3938a6b | passed | `changes`, `ancestry`, `transform` and `stages`. Complete membership for casts, joins, movement and exclusions. Active source hashes and first differences verified. |
| Shared source units | aa1fcf7 | passed | [Eight records](methods/units.md#check-an-earlier-preparation), exact typed digest, 320 and 1180 px keyboard controls at 3938a6b. `unit_labels_upgrade` at c98e63b → aa1fcf7 held the earlier sum of 4892 and checked 26.42 m. |
| Join and pivot identifiers | aa1fcf7 | passed | `matching`, `matching_browser` and `matching_upgrade`. Missing keys, mixed units and rounded integers refused. Earlier results and descendants held for review, including after restart. |
| Unidentified visits | aa1fcf7 | passed | [Identity rules](methods/population.md#present-text-and-unknown-identities). `key_names` and upgrade from 931f417. Blank identities excluded only by explicit selection. Named pairs give 2.5 s. |
| Cohorts and frequencies | aa1fcf7 | passed | `populations` and `key_names`. Distinct units, blank identifiers, missing patterns, overflow, proportions and Wilson intervals on macOS and Linux arm64. |
| Exploring large count tables | ce09e24 | passed | [Complete tables](methods/population.md#inspect-a-long-result) on macOS arm64. Two 10,000-entry views, 1,000 masks, 100 residual pairs, Wilson event and Fisher reference. Filter and paging checks at 320 and 1180 px. |
| Changed responses and odds | 440bdf5 | passed | [One correction](api.md#one-corrected-response) and [a new reference](api.md#when-the-other-outcome-changes). Eight scripts, including `count_changes_browser` at 320 and 1180 px. Verified 40 aligned cells, changed margins, omissions, reordered cells and 104 refusals. |
| Signs of numeric zero | 4a6847f | passed | [Four observations](methods/population.md#which-zero-counts). Shared zero, separate text labels, profile keys, Welch, paired duplicates, Wilson, Fisher and Pearson chi-square. Independent arithmetic and exact replay, including keyboard checks at 320 and 1180 px. |
| Centre and spread | 960241c | passed | `domain`, `reductions` and `translation`. Grouped results, NumAcc4, shifted inputs. |
| Mixed-range quartiles | 9b60b27 | passed | [Fourteen groups](methods/translation.md#measurements-after-the-correction) on both paths, three source types, both orders, six exact replays and the upgrade from cc56008. Each profile stopped one record and one cell above its limit. |
| Covariance and ranks | 960241c | passed | `matrix` and `ordinal`. Common rows, ties, Fisher intervals and constant columns. |
| Association comparisons | 1ed5d98 | passed | [One changed temperature](api.md#compare-associations-after-one-correction) with eight scripts on macOS arm64. All 360 pairs in both directions, changed eligibility, withheld inference, a finite log tail and 128 refused alterations. |
| Spearman order at the endpoints | a987bc1 | passed | [Three vector limits](methods/ranks.md#observations-on-apple-silicon) checked. Five rounded associations distinguished from one exact reversal. All 18 pairs replayed exactly, including the million-row case. |
| Nearly perfect associations | 8bb6e19 | passed | `nearly_affine`, `affine_limits` and three historical upgrades on macOS. [Pearson 1.0.4](methods/centering.md#beyond-a-finite-squared-statistic) retains six formerly refused estimates and checks 45 log tails. |
| Mean contrasts | 88ceb69 | passed | `comparisons`, `centres` and `contrast_bounds`. One-sample, Welch, pooled and paired. Assay uses seven of ten observations. |
| Cancellation and units | 965604e | passed | `unit_scale` and `centres` on macOS and disconnected Linux arm64. 55 scale comparisons and 23 cancellation or separation checks. Additional differences have their own check. |
| Per-unit subtraction | c7b7d03 | passed | `contrast_bounds` on macOS and Linux arm64. One-sample and paired differences, signed ranks and adjacent values. [Known prior failures](methods/centering.md#a-unit-left-out-of-the-total). |
| Trimmed and rank contrasts | 8475394 | passed | `comparisons`, `ordinal`, `secondary` and `rare_events`. Yuen, U, signed rank and Kruskal–Wallis with tied and separated groups. |
| Ties, zeros and uncertainty after an edit | 5dc209a | passed | [Four paired differences](api.md#when-an-exact-test-becomes-unavailable). Two exact p-values, asymptotic boundary and withheld tests. Mean, paired and trimmed intervals and 138 alterations. The one-sample rounding regression at ed9be21 passed after correction. |
| Kruskal–Wallis balance | a1b68fc | passed | [Centred midranks](methods/ranks.md#centred-midranks-in-kruskal101). Seven independent cases, 1,164 permutations, one million ranks in the helper, two historical reviews after 57c1430 and two exact replays. |
| Contingency tables | 8475394 | passed | `secondary` and `comparisons`. Pearson departures and conditional odds. `ordering` enumerated 1,507 tables. `odds_fault` refused 13 solver faults. |
| Extreme rank and Fisher probabilities | 8475394 | passed | [Independent log probabilities](methods/small-probabilities.md). Fifteen checks on macOS and Linux arm64. `rare_upgrade` verified historical warnings and the three replacement methods. |
| Very small test probabilities | 53a901e | passed | [Seventeen direct log comparisons](methods/log-tests.md) on macOS and Linux arm64. `subnormal_upgrade` on macOS reopened five earlier results. |
| One-way tests | 960241c | passed | `comparisons`, `models` and `translation`. Welch and classical F, AtmWtAg. |
| Changes across independent groups | 5dc209a | passed | [Three batches](api.md#compare-three-groups-after-a-correction) with a tie, changed group label and large common shift. Checked marginal limits at 320 and 1180 px on macOS, both variance switches and 116 altered records. |
| Tukey and Kramer | 27ba249 | failed | Twelve interval limits and two probabilities missed the R tolerance across both cases. [Withheld](methods/discrepancies.md). |
| Games–Howell | 27ba249 | failed | Six interval limits and two probabilities missed the R tolerance. [Withheld](methods/discrepancies.md). |
| Least squares | 796909d | passed | `models` and `thresholds` on macOS. All 120,000 rows, changed last observation, scaling, Norris and Longley. Same threshold checks in a disconnected Linux arm64 container. |
| Factorial log probabilities | 8463f08 | passed | [Three coefficients](methods/factorial.md#verifying-underflow-during-an-upgrade) on macOS, harness a0d0526. Independent R 4.6.2 and beta series. Only three text labels changed between the earlier and replacement fits. |
| Numerical projection | 0e7c184 | passed | `projection_upgrade` and `row_streams.py`. Verified membership and every diagnostic byte for two models, with the sampling key retained only in the data stage. |
| HC3 intervals | 960241c | passed | `secondary` and `thresholds`. Two designs, leverage rejection and [independent references](methods/secondary.md). |
| Coefficient plots by unit | 4ac8f15 | passed | [Interval detail](methods/regression-units.md#read-one-coefficient) for classical and HC3 estimates. Keyboard at 320 and 1180 px, perfect fit and five limits. Six Factorial endpoints matched the frozen R values. |
| Comparing variance assumptions | 9b60b27 | passed | [Four comparisons](api.md#compare-two-variance-choices) at two widths. Separate intervals, changed selection, 59 altered comparisons refused including the grouped spread hold. |
| Regression in extreme units | 796909d | passed | [66 rescaling checks](methods/regression-units.md) and four rejected products on both arm64 systems. Keyboard review on macOS retained both prior estimates and exports from a20f77f. |
| Full-width designs and vectors | 27ba249 | passed | `width`. All 32 terms, one additional column refused, 120 matrix pairs, 150,000 vector rows and one million cells. |
| Independent interval diagnostics | 27ba249 | passed | `range_check.py`. 48 values, mirrored contrasts, two-group t identities. The R holds remain in effect. |
| Finite range probabilities | b11c853 | failed | [Finite-df comparison](methods/discrepancies.md#where-the-implementations-diverge) on macOS. SciPy missed seven of 18 probabilities and four cutoffs. Exact bounds exclude two reported tails. Both procedures remain disabled. |
| Numerical cross-check of the finite reference | 81af4e8 | passed | [Joint density of the extremes](methods/discrepancies.md#a-separate-integral-over-the-extreme-observations) on macOS. Two quadrature orders, 42 cases, 96 interval endpoints and both rational tail bounds. The original product methods remain on hold. |
| Multiplicity | f667ef7 | passed | `families`, `family_browser` and `family_replay` on macOS. Both procedures, declared family size, marginal bounds, individual log values, 997 ties, three transfer changes and two compact summaries. |
| Adjusted probabilities near zero | f667ef7 | passed | [140 adjustments](methods/design.md#log-adjustments-by-hypothesis) within the original tolerances on macOS. Checked 80,080 positions in the helper. Two upgrades retained the old exports and replayed the new results. |
| Mathematical quantities | 960241c | passed | `quantities`, `math_checks` and `translation`. Units, domain checks, norm and dot product. |
| Distribution operations | 403d624 | passed | `math_checks`, `tails`, `inversion` and `quantiles` on macOS. All 24 family and operation combinations checked against R. Separate scale checks below. |
| Extreme F, chi-square and normal values | 403d624 | passed | [463 scaled comparisons](methods/distributions.md#extreme-f-chi-square-and-normal-values), seven rational F cutoffs and two required refusals. Two offline Linux R runs and independent decimal checks. |
| Small degrees of freedom | 403d624 | passed | [Independent integrals and inverse checks](methods/precision.md#independent-comparisons) on macOS arm64. 615 probabilities, 84 interior arguments and 60 cutoffs. Direct R endpoint disagreements recorded separately. |
| Translated normal cutoffs | 403d624 | passed | [Adjacency and sign](methods/precision.md#three-adjacent-probabilities). 45 values, three medians, 34 injected faults and two range failures. |
| Student tails and cutoffs | d4360f4 | passed | `tiny_t`, `wide_t`, `inversion` and `student_fault.py`. [Closed-form and decimal checks](methods/distributions.md#extreme-student-cutoffs) and direct R discrepancies retained. |
| Integer cutoffs and probabilities | 322808c | passed | [Discrete jumps and R grids](methods/distributions.md#integer-cutoffs). 1,754 targets, 1,302 direct sums, vector limits, tails and two archived studies. |
| Design refusals | 960241c | passed | `design_rules`, `thresholds` and `populations`. Unsupported dependence, rank loss and missingness. |
| Offline transfer | ebdd9ac | passed | `replay`. Recomputed from originals, same and differing inputs, mandatory diagnostics. |
| Reading a replay discrepancy | cfd536b | passed | [Keyboard review](api.md#verify-locally-or-transfer) on macOS. Exact, within tolerance and different across a build change. Both environment digests, first failed value and a preview invalidated before any import. |
| Discrete and tail comparisons | 4d8184f | passed | [Historical verdicts and new comparisons](methods/precision.md#review-a-distribution-transfer). Five altered references, one upgrade from 403d624 and worker sample checks on macOS. |
| Complete export check | eed86ee | passed | `exchange_check` against 3938a6b on macOS and disconnected Linux arm64. All 97 estimates and 840,035 diagnostic fields checked with historical exports and independent references. Last-record substitution refused. |
| Preparation and export identity | f667ef7 | passed | [Current bindings](methods/compatibility.md#comparison-notes). 79 alterations rejected, 120,007 diagnostic rows checked and a last-row edit detected on macOS arm64. |
| Statistical worker digest | 6cb0e20 | passed | [Coordinator checks](operations/local.md#verify-a-numerical-result). Eight frozen examples, 64 combinations and 15 malformed or altered frames on macOS. Both arm64 platforms passed the 64-operation REST check. |
| Recomputation between systems | 6b939a1 | passed | [Fresh reciprocal replay](evidence/exchange.md#a-second-two-way-replay) on macOS and Linux arm64. Six manifest matches. Exact Motion and Assay. All 13 estimate and 240,006 diagnostic differences in Factorial met the fixed limits in each direction. |
| Client isolation | 3bb1b33 | passed | [Distinct scoped receipts](api.md#compare-two-exact-line-receipts) on macOS and disconnected Linux arm64. Four local refusals, 38 response faults, both frozen hashes, a unit change, denied, incompatible and unavailable endpoints. |
| Browser exchange | c54528e | passed | 23 browser contracts at 6fb1db2 on macOS. Fresh replay, changed environments, restricted inputs, malformed bundles, pending grants, earlier results, 28 result displays and narrow screens. |
| Separate transfer storage | 15bdf02 | passed | A two-library comparison passed in Docker with a separate 64 MiB tmpfs for client exports. The earlier shared-volume attempt stopped below 3 GiB free. |
| REST and operator policy | 3bb1b33 | passed | `interface` validated 65 REST operations. `components` and `reduced_limits` checked component removal, 15 invalid startup lists and an installation without a wait queue. |

## Storage, providers and execution

| Area | Revision | Status | Evidence |
| --- | --- | --- | --- |
| HP1 local isolation | 3f331f1 | passed | `canary`, `access` and `aggregate_grants` in disconnected Linux arm64 containers. Worker, response, receipt, persisted state, control, backup, restore, scope and withdrawal checks. |
| Client grant confirmation | c54528e | passed | `navigation_browser` and `owner_browser` with 6fb1db2. Five changed reviews caused revocation. A simulated connection loss prompted manual revocation. The issued token identified its dataset and stayed masked. |
| Provider address limits | 4f264dc | passed | Provider address and connected peer tests with synthetic inputs. No live provider check. |
| HP1 external surfaces | ebdd9ac | untested | No live bridge, remote log service, provider secret or deployed service. |
| HP2 session lifecycle | a78ea4f | passed | `providers`, `provider_browser` and `provider_access`. Checked creation, replacement, expiry, withdrawal, restart, access and explicit tests locally. Repeated non-browser checks in a disconnected Linux arm64 container with synthetic replies. |
| HP2 simulated session encryption | a78ea4f | passed | [Session tests](operations/providers.md#check-the-simulated-credential-boundary). Independent ephemeral keys, tampered metadata and ciphertext, restore, rotation and cleared retained buffers. No real credentials. |
| HP2 persistent credentials | a78ea4f | blocked | No verified independent key service. Session encryption remains in process. Persistence unavailable. |
| HP3 installation accounting | 71a0421 | passed | 60 provider and catalogue checks with the Go race detector on macOS. [Separate attempt and byte release](operations/providers.md#free-use-controls), lower limits, rolling usage and zero-cost paths. |
| Deadlines around dispatch | 1ee40f9 | passed | [Two distinct timeouts](operations/providers.md#a-transfer-interrupted-at-the-deadline). 100 repetitions per case with the Go race detector on macOS. Zero debits before dispatch, one file and three bytes on a partial response. Four faults detected. |
| Provider accounting integrity | 71a0421 | passed | [Accounting checks](operations/providers.md#free-use-controls) rejected 13 damaged ledgers and six conflicts. Unknown usage blocks provider requests while local Motion replay remains available. |
| Provider usage display | 71a0421 | passed | `record_browser`, `provider_browser`, `provider_edits` and `provider_settings` on macOS. Narrow keyboard flow, offline viewing, edits, release times and unknown balance after damage. |
| HP4 provider contention | 71a0421 | passed | `provider_late`, `provider_quarantine`, `provider_access` and Go tests on macOS. Stale confirmations, races, delays, partial reads and uncertain debits with synthetic services. |
| Overlapping limits and recovery | 71a0421 | passed | `overlap_test.go`, `provider_restore_test.go` and `recovery` on macOS. Lower allowances, later expiries, interrupted files and conflicting debits through restore. |
| Preference edits | de09218 | passed | `provider_edits`, `record_browser`, `provider_access`, `provider_browser` and `provider_settings`. Delayed saves, invalidated previews, concurrent edits and preserved usage on macOS. |
| HP5 preservation | aa13a37 | passed | `recovery`, `reduced_limits`, `pressure`, `retention_policy` and catalogue tests on macOS. Refused three aliases inside the source and retained the withdrawal across restore. |
| HP5 physical reserve | aa13a37 | passed | [Four isolated ext4 trials](evidence/reserve.md) at 512 MiB ± one block. Preserved saved reads, receipts and replay. Refused four maintenance writes without creating destinations. |
| Cleanup during publication | 4ed61ad | passed | [Interrupted library](operations/local.md#check-an-interrupted-library). Routine and pressure cleanup retained two objects after a 48-hour clock jump. Ten race-detector repetitions exercised 120 concurrent publications. Cleanup previews expired on release. |
| Storage through file inspection | 4ed61ad | passed | `TestReservationDuringFileInspection` and `TestNoProviderDebitWithoutInspectionSpace`. A simulated transfer retained its reservation. Six invalid reservations caused no refresh or file debit. |
| Temporary deadlines | 9c85325 | passed | `retention_policy`. Tightening a policy preserves earlier deadlines, reports due bytes once and leaves saved research available. |
| Worker budget | 96218f9 | passed | `allocation` on macOS, both worker types after reopen on small, laptop and large. Preview and execution limits agree. Operator reductions, 64 REST operations and the A–C browser flow also passed. |
| HP6 small service | 6b939a1 | passed | [Four disconnected arm64 trials](evidence/disconnected.md#replacing-a-build-without-changing-the-study-recipes). Two replacements per REST run, browser restore and paired rollback to ba396c7. Service peak 249,729,024 bytes. See aa13a37 for format migration. |
| Browser recovery records | 9e3aa19 | passed | [36 browser trials](evidence/disconnected.md#four-local-measurements) through 6b939a1, including a paired rollback retaining schema 2. Rejected 181 altered browser records and 15 altered update reports. |
| Service measurement integrity | 29a47f6 | passed | `meter.py` on macOS and Linux arm64. 96 invalid inputs refused. All [70 diagnostic launches](evidence/performance.md#paired-worker-memory-readings) returned paired readings. The original cold interruption is retained. |
| Measured study and recovery usage | 9a6bf9c | passed | [Local report](operations/hosting.md#local-service-measurements) computed from 180 timed studies and seven service lifetimes at 6b939a1. Matched independent weighted calculations, request and response counts. Billing inputs remain estimates. |
| Interruption boundaries | 890a5cf | passed | `fault_binary.py`. 128 write points, eight migration stops, ten snapshot and restore stops. |
| Queue state at interruption | 922f052 | passed | [Verified queue state](evidence/disconnected.md#interrupt-a-running-import) with 290,000 rows on macOS arm64. Six validation and six component removal tests with a1b68fc. |
| Interrupted source intake | 4ed61ad | passed | Linux arm64 `upload_crash` using tmpfs. 33 and 65 MiB interruptions, uncertain retries, aged partials, fresh uploads and exact replay. |
| Catalogue integrity | ebdd9ac | passed | `damage` and `TestPrivatePaths`. Six schema changes, 25 link failures and 12 file layouts. |
| Migration across formats | 0d58338 | passed | `upgrade` from ea834f9. Previous receipts, incompatible schema refusal and rollback. |
| Repeated software builds | 4d0ffe1 | passed | [Two installs and two offline builds](evidence/rebuild.md#two-clean-checkouts-after-the-family-adjustment-update) on macOS arm64. Unsigned archives of 57,650,039 bytes. Executable, SPDX inventory, provenance and checksums matched. |
| Build input verification | 7332c04 | passed | [Installation and offline rebuild](evidence/rebuild.md#setup-on-apple-silicon). Toolchain reuse, interruption, archive verification and Motion after unpacking. |
| Interrupted archive transfers | 323ec9c | passed | [Two offline interpreter checks](evidence/rebuild.md#interruptions-before-the-first-archive). 18 transfer cases and six scheme checks on each. All 15,674 compiler files verified on download and offline reuse. |
| Offline container rebuild | 6b939a1 | passed | [Two disconnected Linux arm64 builds](evidence/rebuild.md#linux-arm64-installations-at-6b939a1) matched every installed entry and executable. Both were under 90 MB compressed. Image IDs and export lengths differed. |
| Paired amd64 installs | 4d0ffe1 | passed | [Six builds](evidence/disconnected.md#restoring-the-same-amd64-installation), two for each job. 2,225 entries and 302,558,620 bytes. Each pair matched in executable and installed inventory. Image identifiers differed. |
| Bundle file checks | 975d7ce | passed | `package_inputs.py` on a disposable macOS tree. 22 altered inputs, interrupted output and conflicting candidate directories. |
| Offline package inspection | 4d0ffe1 | passed | [Each clean checkout verified the other](evidence/rebuild.md#two-clean-checkouts-after-the-family-adjustment-update). Both readers checked 2,162 entries and 16 packages and rejected 80 alterations each. |
| Startup inventory | 75c6f78 | passed | `installed.py` on macOS. 15 altered trees and one named pipe refused. Unchanged installations passed before and after. |
| Catalogue runtime | ebdd9ac | passed | `sqlite-info` in an emulated Linux amd64 process. Full [build checks](operations/local.md#check-the-catalogue-build) separately on macOS arm64 and Linux arm64. |
| Native Apple silicon | 4d0ffe1 | passed | [Both clean checkouts](evidence/rebuild.md#two-clean-checkouts-after-the-family-adjustment-update) ran 123 contracts on a 16 GiB M1 Pro. Quickstart, restart, Motion and independent client in the public clone. |
| Native Linux amd64 | 4d0ffe1 | passed | [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49286615732), [draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49286624038), [draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49286641441). All 18 checks passed on their initial attempts. Draft jobs checked out 15efb1b with the branch tree. These runs predate the separate browser job. |
| Separate browser and REST jobs | 32982af | passed | [Dispatcher and aggregate](maintenance/controls.md#validation-on-a-branch) tested locally. 58 REST, 37 browser, 23 estimator and 11 distribution scripts. Independent deliberate failures and clean reruns with offline stubs. GitHub execution requires a separate check. |
| Numerical comparison across amd64 runners | 49bad54 | passed | [Offline review](evidence/exchange.md#solver-reports-from-the-restored-containers) of 4d0ffe1. Three sets of A–C hashes and the two solver values matched earlier checks against independent references. Rejected 24 altered reports. |
| Identical Factorial estimates across amd64 runners | 4d0ffe1 | failed | Two PR containers with identical executable and inventory hashes reported [different solver values](evidence/exchange.md#solver-reports-from-the-restored-containers). The current core hashes differ. Both projections agree within the frozen numerical tolerance. |
| Centered regression discrepancy | 931f417 | passed | [Six traces](evidence/exchange.md#observed-library-targets-in-the-same-calculation) verified by fa69c63. Three jobs reproduced the two discrepancies under controlled library selection. Coefficients (10, 2, −3) agreed. |
| Repeated amd64 recovery | 4d0ffe1 | passed | [Three container jobs](evidence/disconnected.md#restoring-the-same-amd64-installation). Service peaks through 222,220,288 bytes. Two replacements per job, incompatible catalogue refused, withdrawal retained and A–C replays verified. |
| Linux arm64 guest | 6b939a1 | passed | [17 contract scripts](evidence/disconnected.md#four-local-measurements) with one CPU and a 1 GiB limit. Numeric levels, rights, interrupted uploads, pressure, withdrawal, all 65 successful operations and implementation digests. |
| Shared macOS runtime in Docker | 1af6b65 | failed | The [worker probe](evidence/disconnected.md#runtime-location) failed on direct shared storage. Keep the runtime on native storage and recheck the image on the target. |
| Cold and idle measurements | 6b939a1 | passed | [20 launches](evidence/performance.md#clean-starts-and-idle-cost-on-arm64) on disconnected Linux arm64. Readiness p95 0.678 s, final RSS 27,713,536 bytes and 0.0360% idle CPU. No workers at either idle check. |
| Startup record verification | d083b71 | passed | `guards.py` rejected malformed, incomplete and over-budget reports. Four historical guest series passed. |
| Performance record verification | 1bf4faf | passed | [Six independently derived source fingerprints](evidence/performance.md#check-the-six-input-sizes-and-the-timing-records), 21 malformed records and two over-limit cases. Prior failures reproduced. |
| Spill measurement rules | e11a184 | passed | [Timing and three further runs](evidence/performance.md#capture-a-new-spill-series) checked with synthetic controls. The original 30-trial sample is fixed. Checks include copy detection and time to reject an oversized design. Rechecked 127 archived workload groups. |
| Apple silicon startup | 6b939a1 | passed | [20 launches](evidence/performance.md#clean-starts-and-idle-cost-on-arm64) on M1 Pro. Readiness p95 0.575 s, final RSS 12,566,528 bytes and 0.0309% idle CPU. No workers in 300 idle samples. |
| Repeated A to C | 6b939a1 | passed | [372 fresh journeys](evidence/performance.md#fresh-libraries-at-both-widths) across six workloads. The wider Factorial fit had p95 4.40 s on Linux and 3.82 s on macOS. |
| Capacity estimates | 6b939a1 | passed | [Memory and reservations](evidence/performance.md#fresh-libraries-at-both-widths). Under 73.41% of worker reservations. Linux cgroup peak 274,890,752 bytes. |
| Disk spill | a14a4dd | passed | [Three macOS trials](evidence/performance.md#ten-million-records-with-active-maintenance-checks) of 10 million records and 40 columns. All counts and digests matched. Dense design stopped before allocation, spill cleaned, slowest stage 212.331 s. |
| Native laptop spill | 2223e1e | passed | [31 fresh macOS launches](evidence/performance.md#laptop-sort-after-the-reader-update). Largest stage p95 19.908 s, peak scratch 320,020,480 bytes, 31 successful cleanups. Separate from the guest pressure experiment. |
| Docker spill with test client | 403d624 | failed | [Buffered loop volume](evidence/performance.md#buffered-loop-storage-after-windowed-writes). A 1 GiB hard limit alone still allowed a 909,312-byte excess during upload including generator and file cache. |
| Docker spill on ext4 | 6b939a1 | passed | [31 launches](evidence/performance.md#spill-on-a-dedicated-virtual-disk) on Linux arm64. No OOM or excess observed. The cgroup including generator and client reached the full GiB during sorting in 29 trials. No measured headroom. |
| Docker spill with direct I/O | 403d624 | passed | [Same loop volume](evidence/performance.md#direct-io-on-the-same-loop-volume). 31 fresh trials, all source and result hashes matched. Peak 1,073,741,824 bytes reached the limit. No measured headroom. |
| Docker spill with earlier reclaim | 3938a6b | passed | [New Linux arm64 series](evidence/performance.md#repeat-after-the-quiet-warm-up). 31 positive increases, peak charge 968,830,976 bytes including generator and client. Direct I/O, a dedicated pressure threshold and no swap. Earlier failures remain recorded. |
| One GiB administration | aa13a37 | passed | [Migration from 559e6dc](evidence/performance.md#one-gib-with-block-checks). 11 versions, backup and checks in 4.479 s, update and rollback in 42.222 s including replay. |
| Recovery under unchanged methods | aa13a37 | passed | [Update from 4ed61ad](evidence/performance.md#one-gib-with-block-checks) on macOS. Verified 81 study hashes, both executable identities and the predicted environment. Rejected 21 altered records. |
| Review after a paired restore | 6b939a1 | passed | [Native checks](evidence/disconnected.md#what-survived-the-change) against ba396c7 using 1739810. Historical 2/4 held for review. Verified corrected 4/4, withdrawn data and revoked client access. |
| One GiB across a reader update | 6b939a1 | passed | [Paired Apple silicon recovery](evidence/performance.md#one-gib-across-a-change-to-the-reader) from ba396c7 using 403342a. Rechecked 11 versions. Backup and verification 4.751 s. Update, replay and rollback 40.393 s. |
| Reference machines | ebdd9ac | untested | Base M1 with 8 GiB, 8 GiB Intel laptop and four-core x86-64 workstation still needed. |
| Physical media loss | ebdd9ac | untested | Software process interruptions do not establish durability under physical storage failure. |

## Decisions outside local verification

| Area | Revision | Status | Evidence |
| --- | --- | --- | --- |
| Scientific approval | ebdd9ac | blocked | Two simultaneous inference procedures on hold. Independent replication and approval required. |
| Security and rights approval | ebdd9ac | blocked | Needs independent review of containment, provider eligibility and redistribution obligations. |
| Signed build and release | ebdd9ac | blocked | No independent inventory signature, release approval, signed artifact or publication. |
| Repository enforcement | ebdd9ac | untested | Administrator checks still needed for reporting, required checks and default-branch triggers. |
| Live compatibility | ebdd9ac | untested | No public provider acceptance traffic or live hosted service. |
| Optional analysis and readers | ebdd9ac | blocked | Core clearance, per-component locks and independent cases precede the first additions. |
| Optional client bridge | ebdd9ac | blocked | Core clearance and separately reviewed, limited read access required. |
| Extended models and numerics | ebdd9ac | blocked | Core clearance, scientific review, numerical checks and approved runtimes required. |
| Specialized analyses | ebdd9ac | blocked | Core and domain review, component references, resource checks and approvals required. |
