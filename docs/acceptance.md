# Development evidence

Each row covers the stated experiment at the named Git commit. A passing
example does not clear a release gate. The methods, artifacts and deployment
remain under review. Unmeasured targets stay open.

| Experiment | Revision | Status | Reproduction and limits |
| --- | --- | --- | --- |
| HTTP pressure in Linux Docker | 08fe360 | passed | One CPU with a 1 GiB memory ceiling and no network. One stalled grant stopped in 0.008 s and four uploads on dataset withdrawal in 0.013 s. Expiry reclaimed space and shutdown took 0.615 s. `version_pages.py` and the Linux isolation checks passed. |
| HTTP and upload control | 08fe360 | passed | `slow_upload.py` on macOS arm64. Four partial sends consumed ordinary admission. Health and status remained available and a fifth ordinary request returned 429. Grant and source withdrawal stopped them within 0.006 s on both repeats. Expiry and shutdown left no drafts. `TestConnectionBudget` and `TestPriorityUnderLoad` passed under the race detector. |
| Request life before upload tracking | 036ecf7 | failed | An incomplete upload retained its allocation beyond four seconds after removal of the bearer. The test kept the socket open. See `slow_upload.py` on the later build. |
| Version selection | 036ecf7 | passed | `version_pages.py`, `library.py`, `interface.py` and browser tests on macOS arm64. Enumerated all 21 large versions across short pages. Selectors exposed no sample values. Opening details rechecked access. |
| Scientific row comparison | 8269c57 | passed | `compare_keys.py`, `differences.py` and `interface.py` passed on macOS arm64 and disconnected Linux arm64 Docker. Moved, inserted and deleted rows, different representations and units, long prefixes, duplicate keys, 64 and 65 edits, 225 changes on a wide table. Browser inspected long text at 320 px. |
| General comparison coverage | eacc60f | failed | The ordinary table comparison omitted the edit total and stopped at the first 65 positions. Retained the fixed edit expectations and supplied the explicit dimensionless unit for the numeric test key. |
| Isolation test call | 4acd54b | passed | The Linux arm64 container ran `cgroups.py --worker` with the reviewed scratch limit. Own cgroup limit reads passed and other control reads failed as required. All platforms check the argument binding. |
| Linux packaging check | 87c4735 | failed | [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49148597022) and both draft checks failed the Linux-only confinement test. Its standalone caller omitted the new scratch argument. Reproduced under disconnected Linux arm64 Docker. |
| Transaction interruptions | 8a38690 | passed | `fault_binary.py` verified eight migration cut points and 128 process exits on macOS arm64 with the control allowance and retry ledger active. |
| Storage update, old snapshot and binary | 8a38690 | passed | [Disconnected Linux arm64 simulation](evidence/disconnected.md#storage-pressure-and-coordinator-recovery). Four REST service lifetimes, three browser services, one CPU, a 1 GiB memory limit, verified prior results and rollback. |
| Protected writes in Linux Docker | 8a38690 | passed | `pressure.py`, `motion.py`, `providers.py`, `interface.py` and `validation.py` passed on disconnected Linux arm64 Docker. The contract check used the hash-locked test validator in a separate read-only mount. |
| Refusals and control allowance | 8a38690 | passed | `make check` and `pressure.py` on macOS arm64. Apply three reviewed temporary quotas after verified backups. Read, refuse 25 uploads without allocating records, export twice with one key, remove only the chosen dataset and replay. |
| Scratch, migration and write boundaries | ead1f17 | passed | `fault_binary.py` on macOS arm64. Eight migration interruptions and 128 abrupt exits around data, job, export and removal transactions. `supervision.py`, `replay.py` and `changes.py` also passed in Linux arm64 Docker with network disabled. |
| Late capacity failure | 0a21797 | passed | `TestLateAdmission` under the race detector injected excessive page growth and reduced free space before commit. Both rolled back. The API tests reproduced the 120,000-row fit, modification and scaling, HC3 and three NIST checks on the implementation tree. |
| Worker and output accounting | 834da74 | passed | `TestScratchCapacity`, `TestWorkAccounting` and `TestLimitsAndReserve` on macOS arm64. One shared scratch allowance on small, separate queued outputs and repeated release. |
| Coordinator loss on Linux | 27d9e7f | passed | Three `supervision.py` runs in Linux arm64 Docker, 1 CPU and 1 GiB with networking disabled. Four detached starts denied each time. Worker exited in 0.002493, 0.002131 and 0.001866 s after coordinator loss. |
| Coordinator loss on macOS | 27d9e7f | passed | `supervision.py` on macOS arm64 denied four detached starts. Observed worker termination in 0.003002, 0.006170 and 0.005233 s. These are individual measurements. Native calls can delay the observer. |
| Worker continued after coordinator exit | 9be7aca | failed | A 460,000-row validation continued for 3.597476 s on macOS arm64 after a forced coordinator exit. Added explicit parent binding and a wall timer. |
| Independent request cancellation | 9be7aca | passed | `TestOperationWaiters` with 100 concurrent waiters, 15 repetitions under the race detector. `lifetimes.py` passed four repeats across validation, logout and withdrawal. |
| Unrelated operation delayed revocation | e5b71df | failed | `lifetimes.py` selected distinct operation digests with the same first digit. A long review prevented withdrawal. The replacement locks by full scoped key. |
| Disclosure lifetime | ef64e4f | passed | `TestDisclosureLifetime` withdrew authorization after the first 64 KiB. The active stream ended short of its announced length. A new read failed. |
| Queue rotation and exclusion | d1f6d8e | passed | `TestFairRotation`, `TestCancelledRotation` and `TestDatasetAndJobSlots`. Rotate principals, preserve their ordering and prevent two writers for the same dataset. |
| GitHub pivot correction | 2c8bf7e | passed | [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49145509578) and [draft](https://github.com/sezeryavuz/lite-compute/actions/runs/49145513202) passed all four jobs. Standalone macOS arm64 clone passed clean installation, API, science, browser, recovery and offline packaging checks. |
| Standalone macOS pivot trial | deeef7f | passed | The clean checkout passed on macOS arm64. Linux exposed excessive worker memory in the same revision. See the Ubuntu failure below. |
| Wide pivot after reducing intermediate state | 14bef4a | passed | `budget.py`, `changes.py` and `interpretation.py` passed on macOS arm64 and in disconnected Linux arm64 Docker with 1 CPU and 1 GiB. On the Mac `python3 -B tests/performance/pivot.py ./litecompute` passed 12 repeats on a fresh build. Largest 10 ms sample was 88,195,072 bytes for the worker, 120,848,384 for the process tree. The sparse case checked order, absent values and failed measurements |
| Wide pivot repetitions | e5194aa | failed | Four of twelve repetitions of the original `budget.py` pivot reached the resource ceiling on macOS arm64. Peak sampled worker 739,852,288 bytes. The filtered aggregates consumed memory before writing the table |
| Preparation decisions | e5194aa | passed | `changes.py`, `interface.py`, `prepare_browser.py`, `go test -race ./...`, 33 interrupted writes and 25 damaged references. Compared all ascending ordinal sets for changed, moved, excluded and unmatched records against independent byte maps. Checked 63 operations. Unmatched records include both sides of an inner join |
| Wide pivot on Ubuntu | deeef7f | failed | Both [branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49144310550) and [draft](https://github.com/sezeryavuz/lite-compute/actions/runs/49144315081) refused the 128-level preview in `budget.py` with TABLE. Package and container jobs passed. Both required checks failed |
| Cross-format browser recovery | c06af4e | passed | [Disconnected browser upgrade](evidence/browser-upgrade-6acc320.jsonl) through 559e6dc and 6acc320. Two separate Chrome profiles. All three replayed digests on the restored prior build matched the exports |
| One GiB across catalogue formats | 6acc320 | passed | [Mac drill](evidence/performance.md#format-2-and-one-gib-of-uploads) with 3f9a751. Backup and checks 6.257 s, migration 5.695 s, update and rollback through verification 56.557 s. Eleven version identities, A–C and a withdrawal preserved |
| One CPU format transition | 6acc320 | passed | [Linux arm64 REST and browser trials](evidence/disconnected.md#format-2-recovery). 559e6dc to 6acc320 under disconnected Docker. Two replacements and a rollback. Peak memory 317,931,520 bytes. Separate new-build browser sessions reproduced A–C after restore |
| Migration fault boundaries | 6acc320 | passed | `fault_binary.py` on the implementation tree before commit. Eight migration and 119 additional abrupt exits. Every restart checked the prior or current format and preserved references. A separate recovery suite refused 24 damaged graphs and restored the library |
| Migration and paired rollback | 6acc320 | passed | `upgrade.py` on macOS arm64 from ea834f9. Both builds verified the format 1 snapshot. The migrated library preserved every prior export. The prior binary restored its paired snapshot with current controls, enforced a withdrawal and replayed four original runs exactly. The migrated state retained its newer records. `retired_browser.py` checked the replacement warning |
| Earlier reader on a newer object graph | cdede29 | failed | `upgrade.py` with ea834f9 preserved old records on upgrade. The prior executable could not verify the extra membership role on a direct downgrade. Use the explicit stopped migration and paired restore starting at 6acc320 |
| Complete population review | cdede29 | passed | `membership.py`, `member_browser.py` and `interface.py` on macOS arm64. Exact compatibility, independent bitmaps for 701 records, grants, restart, no-cache replay and keyboard navigation at 320 px. Checked all 62 REST operations. The service rejected an unauthorized grant at issuance |
| Admission across inputs | 3d9e217 | passed | `budget.py`, `trees.py`, `prepare_browser.py` and Go race suite on macOS arm64. Rejected one extra step, join, derived column, pivot level and scalar evaluation. Shared ancestors counted once. Accepted a 500,000-row intermediate and rejected 500,001 in the estimator |
| Edited draft handling | 3f9a751 | passed | Four [GitHub jobs](https://github.com/sezeryavuz/lite-compute/actions/runs/49142355506) succeeded after the draft description changed |
| Replay of nested arithmetic | 6b721c2 | passed | `trees.py`, `quantities.py`, `transform.py`, `prepare_browser.py` and `ancestry.py` on macOS arm64. Replayed 64 nodes and eight levels. Rejected 65 nodes, nine levels, missing and extra operands, and precision loss. Browser preview reached eight levels |
| Bounded page readers | 48e13f3 | passed | `parquet_files.py` at f1b0c03 fixed four input variants. `parquet_pages.py` covered page versions 1 and 2, plain and gzip data, CRC, 16 MiB and one extra byte, dictionary expansion, six compression options and 16 invalid layouts. Inspected import at 320 px on macOS arm64 |
| Bounded flat records | 696531a | passed | `text_bounds.py` on macOS arm64. Checked 5,000 nested levels, duplicate keys, escapes, 1 MiB and one extra byte, 128 vs 129 columns and clipped field proposals |
| Full installation from a public checkout | 3f9a751 | passed | Fresh native macOS arm64 clone. Installed from verified inputs, started on loopback, reopened the library, ran the consumer, quality and studies suites and built and tested the offline archive |
| Public workflow and family checks | 3f9a751 | passed | GitHub [branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49140381855) and [draft](https://github.com/sezeryavuz/lite-compute/actions/runs/49140384940) checks each passed four jobs. Zero workflow artifacts |
| Typed byte limit | 3f9a751 | failed | The earlier reader honored the 8,192-row cut but missed all three byte cuts in `partitions.json`. Individual records were streamed. This affected partition identity on long fields |
| Bounded partition identity | bcf975a | passed | `partition_reference.py` at ddb9930 fixed four independent targets. `partitions.py`, five formats, transformation, ancestry, replay and stage hashes passed on macOS arm64, including 8 MiB and one extra byte |
| Complete families and individual intervals | 4eaf599 | passed | `families.py`, `family_browser.py` and `apispec.py` on macOS arm64. R Holm and BH comparisons with unsorted ties, ordinary inputs, six labelled intervals, 1,000 vs 1,001 tests, restricted receipts and replay. Three consecutive narrow runs and a fresh build passed after an initial development timeout |
| Descriptive projection review | 4eaf599 | passed | `design_rules.py` rejected adjacent large integers collapsing to one binary64 value for a norm and a description, even when their measure also names the descriptive key |
| Refreshed walkthrough | 4eaf599 | passed | Rebuilt on Apple silicon. `make check`, `motion.py` and `browser.py` with [local captures](assets/README.md). Fresh exact replays of four exports. Assay took 18.522 s end to end while other tests ran. This run verifies functionality only |
| Clean build after origin correction | 559e6dc | passed | Local standalone clone on macOS arm64, fresh tool and dependency acquisition, `quality.sh` and `studies.sh` with hash-checked references, browser, offline archive and interruption tests. No tracked changes after execution |
| Restored service on the new numerical build | 559e6dc | passed | [Disconnected Linux service](evidence/disconnected.md). One active plus four waiting, 20 duplicates, 0.096 s cancellation, two replacements and restored hashes. Peak 239,403,008 bytes |
| Gateway stripped validation preference | 559e6dc | failed | Browser timed out before freezing the first example in the isolated VM. Synchronous schema validation could not supply the requested job ticket |
| Gateway and service after restore | c1f52b4 | passed | Fixed header forwarding around unchanged 559e6dc service. Six HTTP 202 validations across two browser sessions and exact replays for all three cases |
| Pair plots and matrix coordinates | f6d9f2f | passed | `matrix.py` and `matrix_browser.py` on macOS arm64. Checked every pair, 144 full-population ranks, 16 versus 17 columns, common exclusions, replay and 320 px keyboard inspection |
| Cross-platform replay after baseline correction | 559e6dc | passed | [Three transfers](evidence/exchange.md). Mac to disconnected Linux arm64. Motion exact. Assay and Factorial within tolerance. All 120,000 diagnostics compared |
| Linux arm64 numerical revision | 559e6dc | passed | Restaged exact checkout on dedicated test volume. `translation.py`, `thresholds.py`, `design_rules.py` and `secondary.py` passed in the disconnected image at 1 GiB and one CPU. The guest reports no swap-limit capability |
| Insufficient space at first boot | 559e6dc | passed | Disconnected Linux arm64 trial refused to initialize the small profile with 3,034,516 KiB available. The launch harness expected success and stopped |
| Guest test inputs | 559e6dc | failed | An older test archive omitted new R reference rows during the first eligible Linux run. No result admitted for the missing cases |
| Large common datum | 559e6dc | passed | `translation.py` on macOS arm64. Both input orders, 12 calculations plus grouped IQR and MAD matched the [fixed comparisons](methods/translation.md). New implementation IDs require separate review |
| Earlier comparison and spread calculations | 5312ce4 | failed | The expanded test detected incorrect ANOVA residuals, variances, eta squared and grouped IQR and MAD. The F statistic and its probability matched |
| Baseline and cancellation challenge | b2c617d | failed | 11 of 12 cases missed the original threshold or refused an eligible input in each order. [Selected values and full references](methods/translation.md) |
| Method search | 0aac784 | passed | Static role matching, schema-specific blocks, operator limits, source test references, 61 REST operations and browser searches for the tie rule |
| Sampling design review | 790be79 | passed | `design_rules.py` and `choices_browser.py` exercised missing or duplicate keys, dependence flags, ordered comparisons, complete families, parameter types and explicit confirmation |
| Condition and leverage cutoffs | 604c3b4 | passed | Analytic design families in `conditioning.py`, public preview and fits in `thresholds.py`. `solver_fault.py` refused three solver failures, coefficient disagreement and lack of orthogonality |
| Tail correction on Ubuntu | 42e8d59 | passed | [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49136105970) and [draft request](https://github.com/sezeryavuz/lite-compute/actions/runs/49136110038) each passed four jobs. Zero retained artifacts |
| Tail correction from a remote checkout | 42e8d59 | passed | macOS arm64 clean clone, quickstart and reopen, external receipt client, replay, quality and studies suites. Archive 57,329,065 bytes |
| Distribution 1.0.1 | 4e209b4 | passed | `tails.py` compared 14 log tails or densities to frozen R targets, verified five genuine boundary zeros and refused 1.0.0. Historical discrepancy retained below |
| Restricted aggregate projection | 4e209b4 | passed | `aggregate_grants.py` checked Cramér's V by absolute phi, withheld category names, cells and diagnostics, refused broader scopes and replayed both reproducible modes |
| Withdrawn distribution tails | 0f787bf | failed | `tails.py` against 1.0.0 produced zero for two nonzero discrete tails and missing logs for two continuous cases. [Reproduction](methods/distributions.md) |
| Tail upgrade interface | 4e209b4 | passed | `retired_browser.py` with ea834f9 and 4e209b4 on macOS arm64. Warning, blocked rerun, explicit manual replacement, correct new log value and preserved history at 320 pixels |
| Expanded reference set | 4e209b4 | passed | `secondary.py` matched WRS2, sandwich, factor and interaction models, four conditional fits and Pearson residuals. [Independent calculations and precision caveat](methods/secondary.md) |
| Additional scientific oracles | 0f787bf | passed | Isolated R 4.6.2 and [statsmodels comparison](../tests/science/check_hc3.py). Maximum absolute difference below 7.2e-15. Independent 80-digit conditional inversion matched R with explicit root accuracy |
| Population summaries | ebaec2f | passed | `populations.py` checked [group counts](methods/population.md), pattern overflow, 10,000 versus 10,001 categories, unknown units, Wilson boundaries, zero denominators and minimum chi-square expectation |
| Ordinal comparisons | ebaec2f | passed | `ordinal.py` checked declared ordering, reversals, average ranks, rounded paired differences, all 70 allocations of an eight-record U example and four algorithm boundaries. See [conventions](methods/ranks.md) |
| Grouped moments | 3433545 | passed | `accumulator.py` against fractions and `reductions.py` against R. Fractional MAD, both divisors, two orders and rejection of dense work over the vector limit |
| Clean Apple silicon build | ebaec2f | passed | Separate clone, verified inputs, `quality.sh` and `studies.sh`, including 108 interruption points, canaries, all 61 documented REST operations and seven browser suites. This build predates the log-tail correction |
| Ubuntu checks after process sampling fix | 6fd5d6d | passed | [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49132715077) and [draft request](https://github.com/sezeryavuz/lite-compute/actions/runs/49132720578) each finished with four successful jobs, no retained artifacts |
| Implementation hashes | 9fde264 | passed | `stages.py` independently hashed source bytes, rejected damaged pins and identified reader, preparation and numerical changes on macOS arm64 |
| Previous development build | 9fde264 | passed | `upgrade.py` opened records from ea834f9, checked unchanged exports, classified the new reader and verified both old replays after rollback |
| Units and precision | 9fde264 | passed | `quantities.py` checked temperature differences, compound dimensions, precision, underflow and artificial ties. `interpretation.py` checked censoring, carried reasons and source offsets |
| Linux arm64 interpretation | 4ed4b93 | passed | Disconnected local image b3f65114d34b, capped at 1 GiB. Interpretation, transformation, lineage and canary suites |
| Import label | 4ed4b93 | failed | The browser contract expected the former sentinel label after a wording change |
| Reviewed count and reason | ecf6609 | passed | Visible table cell verified during narrow-screen import, including the selected missingness reason and count |
| Linux worker sampling | 2a6c93e | failed | [Branch job](https://github.com/sezeryavuz/lite-compute/actions/runs/49130151720) lost process visibility at one environment read. Aggregate failed closed |
| PR worker sampling | 2a6c93e | passed | [Pull request](https://github.com/sezeryavuz/lite-compute/actions/runs/49130156599), four jobs successful. Neither event retained artifacts |
| Complete canary sample | 8ecc5b4 | passed | Three isolated Linux arm64 trials with the 8d5f2e7 image. A partial or denied sample cannot count. macOS arm64 contract also passed |
| Independent reference additions | 06860cc | passed | `tests/science/reference.sh` reproduced prior vectors and added three fractional tables and three ordinal statistics in R 4.6.2. The small Wilson reference emits an approximation warning |
| Standalone development install | dc4e9a0 | passed | Fresh remote clone, macOS arm64. Documented start and reopen, full source, package, independent references, REST and seven browser suites. 57,253,064 archive bytes, 174,178,851 installed |
| Native Ubuntu 24.04 amd64 | dc4e9a0 | passed | [Branch validation](https://github.com/sezeryavuz/lite-compute/actions/runs/49126863736) and [PR checks](https://github.com/sezeryavuz/lite-compute/actions/runs/49126867769), four successes each including aggregate, zero retained artifacts. [Trial scope](evidence/disconnected.md#amd64-runner-trial) |
| Reference graph damage | ea834f9 | passed | `damage.py` verified 22 independently damaged catalogues rejected before cleanup despite valid SQLite pages and foreign keys |
| Cancellable review | ea834f9 | passed | `validation.py` checked 20 submissions of one intent, four waiting slots, revoked clients, corrections, cancellation and interrupted restart. `import_browser.py` covered keyboard resume on a narrow screen during development |
| Trace a record | ea834f9 | passed | `ancestry.py` and `prepare_browser.py` on macOS arm64. Exact decimals, line spans, group membership hashes, join and reshape mappings, keyboard links, client identity and ancestor withdrawal |
| Recovery counters and grace | d12e575 | passed | `go test -race ./internal/catalog` checked activity at startup, protected active writes and exact expiry boundaries. Abandoned partial uploads retained for one hour before cleanup |
| Source quickstart | c1ec458 | passed | Two starts with the documented launcher and default port on macOS arm64. Control-C, reopen, read the original and verify Motion exactly. Full standalone check suite including all seven browser suites |
| Responsive walkthrough | c1ec458 | passed | Synthetic studies on 2b65241, 320 px and desktop, light and dark. `tests/maintenance/artwork.py` verifies the digest, labels and geometry |
| Preparation form | c1ec458 | passed | `prepare_browser.py` covers calculated quantities, conversion, duplicate-key stop, multi-source replay and withdrawal |
| REST description | 9fde264 | passed | [61 operations](api.md) and 135 schemas. `apispec.py` checks local references and route coverage, `interface.py` checks live local wire shapes and review headers |
| Unsupported secret submission | e4d9945 | passed | `providers.py` withheld the entire body with Expect and received 403. Simulated credential rotation and canary checks on macOS |
| Offline package | e4d9945 | passed | Clean macOS arm64 archive 57,250,952 bytes, installed 174,161,583. Verified checksums, SPDX inventory and unsigned provenance, unpacked example and fresh replay |
| Gross service estimates | 732729c | passed | [Hypothetical scenarios](operations/hosting.md#gross-monthly-estimate-in-usd), unit prices and malformed inputs in `tests/maintenance/usage.py` |
| Hosted platform | 732729c | untested | Live ingress, volume, recovery, runtime controls, logs, resource readings and charges need separate authority |
| Exact motion | 4ece2bd | passed | Independent rational fit, nine digests, both corrections and exclusion masks in `tests/science/independent.py` and `tests/contract/motion.py` |
| File import and interpretation | 8142144 | passed | `formats.py` with 27 parser controls, `import_browser.py` on a 320 px viewport. Permission stop, explicit null token and corrected version |
| Independent selection | 8142144 | passed | `choices_browser.py` iterated the typed catalogue. Clustered inference blocked, missing rule explicit, new filter invalidated the preview. Welch and grouped moments from the form |
| Private replay | 8142144 | passed | `private_replay.py` and `replay.py`. All three exports denied, 20 repeated submissions, restart, corrupted input and original-only reconstruction of the prepared assay |
| Comparison | 8142144 | passed | `differences.py` with lexical, numeric, unit, population and method changes, permissions and corruption checks |
| Browser | 8142144 | passed | `tests/contract/browser.py` imported, inspected, fitted and replayed three examples in separate macOS arm64 libraries |
| Result tables and charts | ffa7705 | passed | `result_browser.py` checked 28 views with real synthetic runs, narrow layouts and literal markup. `browser.py` checked the exact line and all worked studies |
| Exact full-table comparison | c3a8103 | passed | `motion.py` locates a one-millionth correction at record 258 beyond the sample. Last-row factorial comparison also passed in `models.py` |
| Typed sources | d752921 | passed | `formats.py` and `transform.py` on macOS and Linux arm64. Five readers, 18 negative parser cases, grouping, joins, reshape, upstream withdrawal |
| Descriptions and mathematics | 5521fd1 | passed | `domain.py` and `math_checks.py` with frozen references, including NumAcc4, six distribution families and four operations each |
| Inference | 5521fd1 | passed | `comparisons.py` and `models.py` with R 4.6.2 vectors, all 120,000 factorial rows, last-row edit, rescaling, HC3, Norris, Longley and AtmWtAg |
| Post-hoc inference | 5521fd1 | failed | [Nine differences](methods/discrepancies.md). Both procedures are unavailable. Tests for the holds passed |
| Origin byte checks | a71848c | passed | `replay.py` with both materializations temporarily unavailable. Full source rebuild, duplicate, length and graph rejection |
| Floating replay | 7508f4c | passed | `go test -race ./internal/verification`, `replay.py` with bounded changes, missing diagnostics and last-row counterexample |
| Regression 1.0.0 cross-system transfer | 7508f4c | failed | [Disagreement](methods/factorial.md) in normal quantile positions and solver checks. Both original regression implementations withdrawn |
| Regression 1.0.1 | a365502 | passed | [Independent 120,000-row reference](../tests/science/factorial_diagnostics.py), models, rank controls, HC3 and certified tests on macOS. [Linux transfer](evidence/exchange.md) with fixed bounds. Independent human review pending |
| Larger-than-buffer operations | f301b41 | passed | [30 laptop and three larger drills](evidence/performance.md), independent full hashes, early dense rejection and scratch checks on macOS arm64 |
| Client disclosure | 4ef14fa | passed | `consumer.py` runs a standalone reader, checks scoped summaries, twenty retries, expired access and incompatible or unavailable endpoints |
| Scoped clients | 37d75d2 | passed | `access.py` checked grants, cross-library reads, token separation, expiry, withdrawal, Welch and exact replay |
| HP1 synthetic isolation | c891ab2 | passed | `canary.py`, `provider_browser.py`, `providers.py` on macOS. Field clearing on navigation, failure and submission. No observed disclosure to storage, console, local URLs, child commands, exports, backups or restores |
| HP1 external surfaces | c891ab2 | untested | No external integrations, live credentials, external logs or crash collection exercised |
| HP2 simulated lifecycle | c891ab2 | passed | Rotation, expiry, disconnect, prior generation rejection, restart and recovery. No real keys used |
| HP2 persistence | c891ab2 | blocked | No verified separate key store. Persistence remains unavailable |
| HP3 synthetic accounting | be650cc | passed | `go test -race ./internal/provider`, shared metadata and file windows, two 64 MiB streams, failed reads and tighter limits |
| HP4 simulated contention | be650cc | passed | Concurrent final allowance, partial body deadline, rate signals, restart, 20 same-key transfers and changed-record rejection |
| HP5 capacity | dc5764a | passed | `go test -race ./internal/catalog` and `recovery.py`. Thresholds, expiry, stale previews, policy preservation, ledger protection and migration rollback |
| Owner controls | b7d0265 | passed | `owner_browser.py` on macOS. Preview kept the catalogue identical. Receipt access was temporary, stale deletion refused and withdrawal enforced |
| HP6 local simulation | a365502 | passed | [Disconnected single trial](evidence/hosted-a365502.jsonl), one slot, overloaded queue, cancellation, two replacements, incompatible migration and three restored replays |
| HP6 disconnected browser | 8d5f2e7 | passed | [Full browser and REST trials](evidence/disconnected.md) including rollback to a365502, exact A–C replays, zero reported provider requests, separate browser RSS and measured cgroups |
| Catalogue filters | 69d8d1f | passed | `library.py` checks permissions, post-access pagination, schema compatibility and exclusion of row values from search |
| Initial performance | f301b41 | passed | [Cold starts and timing distributions](evidence/performance.md) on development hardware. Predates full source rebuild |
| Full rebuild performance | a365502 | passed | [372 observations](evidence/performance.md) across macOS arm64 and a disconnected arm64 Linux guest. Recorded warm-ups, all measured p95 limits and cgroup peaks |
| Reference hardware | a365502 | untested | Remaining 8 GiB base M1, 8 GiB Intel laptop and four-core x86-64 larger workstation trials |
| Administration at 1 GiB | a2c9c44 | passed | [Mac rehearsal](evidence/admin-a2c9c44.json) from a365502, independently checked 1,097,667,636 bytes, preserved withdrawals, reverified 11 versions and all three replays |
| Native sandbox | f668efc | passed | Startup probes and `go test ./internal/runner` on macOS arm64, Linux arm64 probe in Docker. See later native Ubuntu trial |
| Docker cross-build | 37d75d2 | passed | Linux amd64 image assembled on an arm64 host. Execution is a separate gate |
| Clean acquisition | a7c2f18 | passed | Standalone macOS arm64 clone including acquisition, quality, performance references, offline package, scientific and browser contracts |
| Offline archives | df7ea50 | passed | Two standalone macOS arm64 builds with identical archive, SBOM and provenance bytes. Archive 57,117,121 bytes, installed 173,554,345. Both unpacked copies passed the probe and motion replay |
| Attribution | e798c45 | passed | Local macOS package and license set checks. Archive 57,123,697 bytes, installed 173,593,504. Complete inventory review still required |
| Maintainer exercises | 3c5edf1 | passed | Five local runbook checks, including malformed input, numerical discrepancy, unsafe provider and issue handling |
| Standalone GitHub clone | 0f64368 | passed | macOS arm64 install, probe, default port, reopen, exact replay, external receipt reader and archive checks |
| Short free-text searches | 0f64368 | failed | One intermittent assertion on the kg filter. A short unit could occur within an opaque ID |
| Exact ID filter | 0e2f8fb | passed | Deterministic collision test and three fresh library contracts. Unit fragments still match human metadata |
| Initial hosted native CI | 0f64368 | failed | [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49126288060) and [PR](https://github.com/sezeryavuz/lite-compute/actions/runs/49126295162) stopped at the native Ubuntu worker probe. Required check failed closed |
| Initial hosted container CI | 0f64368 | passed | Both disconnected amd64 container checks completed |
| Linux cgroup read scope | 8867e22 | passed | Dedicated arm64 guest, nested and root cgroups. Worker probes, sibling denials and 12 invalid memberships. Native Ubuntu retest recorded separately |
| Repository enforcement | 0f64368 | untested | Branch definitions and controls are separate. Rulesets, contributor controls and reporting activation require an administrator |
| Independent science review | ba38ad6 | blocked | Discrepancies and signatures outstanding |
| Security and rights review | ba38ad6 | blocked | Independent reviewers and confidential reporting configuration required |
| Release | ba38ad6 | blocked | No approval, tag, signature, publication or live validation |
| Runtime inventory signature | e4d9945 | blocked | Local binary and worker hashes checked. Independent signing outstanding |
| Process interruption | d12e575 | passed | 108 [test-only cuts](maintenance/release.md#interrupt-commits-locally) from temporary file creation through commit and lost acknowledgements on macOS arm64. Abrupt process loss only |
| Physical power and filesystem failure | a76906d | untested | Durability across actual drive failure and hardware cache loss requires separate qualification |
| E1 optional analysis and imports | e4d9945 | blocked | Core release approval, independent locks, references and rights needed |
| E1 optional client bridge | e4d9945 | blocked | Requires the core release, explicit access and separate client review |
| E2 extensions | e4d9945 | blocked | Core release and domain, matrix, random-number and model reviews outstanding |
| E3 extensions | e4d9945 | blocked | Core release and component-specific runtime and scientific approvals outstanding |

For a local container trial, first build the image at the commit under review.
Use a Linux Docker host with cgroup v2 for full resource accounting. All Docker
resources created by the test have a unique development prefix.

```sh
docker build --build-arg REVISION="$(git rev-parse HEAD)" -t lite-compute-dev:local .
LC_HOSTED_FULL=1 python3 tests/performance/hosted.py lite-compute-dev:local
python3 tests/performance/cold.py lite-compute-dev:local
```

The measured peak includes all processes in the service cgroup. The client
runs outside that cgroup in the service's disconnected network namespace.
The CPU fraction uses one core as the denominator. RSS sums can count
shared pages more than once. Disk samples use allocated blocks. The API
reports logical bytes. Individual maxima may occur at different times.
A single trial cannot establish a 95th percentile.
