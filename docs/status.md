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
| Unit and interval labels | 28b1187 | passed | `temperature`, `temperature_upgrade` and `result_browser`. Grouped denominators, temperature differences and historical warnings after upgrade. |
| Correction explanations | edd4a21 | passed | `owner_browser`, `result_browser` and `differences`. Exact fractions, small shifts in floating-point estimates, stable estimates and edits outside the selection. |
| Walkthrough images | c326230 | passed | `artwork.py` checked seven [captures](assets/README.md), four responsive variants and four invalid files. |
| Reader interpretations | 960241c | passed | `formats`, `interpretation`, `text_bounds`, `parquet_pages` and `partitions`. Five general readers. |
| Preparation and lineage | ebdd9ac | passed | `changes`. Complete membership for casts, joins, movement and exclusions. |
| Cohorts and frequencies | 960241c | passed | `populations`. Distinct units, missing patterns, overflow, proportions and Wilson intervals. |
| Centre and spread | 960241c | passed | `domain`, `reductions` and `translation`. Grouped results, NumAcc4, shifted inputs. |
| Covariance and ranks | 960241c | passed | `matrix` and `ordinal`. Common rows, ties, Fisher intervals and constant columns. |
| Mean contrasts | 960241c | passed | `math_checks` and `comparisons`. One sample, Welch, pooled and paired. Assay uses seven of ten observations. |
| Trimmed and rank contrasts | 8475394 | passed | `comparisons`, `ordinal`, `secondary` and `rare_events`. Yuen, U, signed rank and Kruskal–Wallis with tied and separated groups. |
| Contingency tables | 8475394 | passed | `secondary` and `comparisons`. Pearson departures and conditional odds. `ordering` enumerated 1,507 tables. `odds_fault` refused 13 solver faults. |
| Extreme rank and Fisher probabilities | 8475394 | passed | [Independent log probabilities](methods/small-probabilities.md). Fifteen checks on macOS and Linux arm64. `rare_upgrade` verified historical warnings and the three replacement methods. |
| One-way tests | 960241c | passed | `comparisons`, `models` and `translation`. Welch and classical F, AtmWtAg. |
| Tukey and Kramer | 27ba249 | failed | Twelve interval limits and two probabilities missed the R tolerance across both cases. [Withheld](methods/discrepancies.md). |
| Games–Howell | 27ba249 | failed | Six interval limits and two probabilities missed the R tolerance. [Withheld](methods/discrepancies.md). |
| Least squares | 960241c | passed | `models`, `thresholds`. All 120,000 rows, final row change, Norris and Longley. |
| HC3 intervals | 960241c | passed | `secondary` and `thresholds`. Two designs, leverage rejection and [independent references](methods/secondary.md). |
| Full-width designs and vectors | 27ba249 | passed | `width`. All 32 terms, one additional column refused, 120 matrix pairs, 150,000 vector rows and one million cells. |
| Independent interval diagnostics | 27ba249 | passed | `range_check.py`. 48 values, mirrored contrasts, two-group t identities. The R holds remain in effect. |
| Multiplicity | 960241c | passed | `families`. Planned family, Holm, Benjamini–Hochberg, marginal intervals. |
| Mathematical quantities | 960241c | passed | `quantities`, `math_checks` and `translation`. Units, domain checks, norm and dot product. |
| Distribution operations | 960241c | passed | `math_checks` and `tails`. Six families and four operations, including underflow. |
| Design refusals | 960241c | passed | `design_rules`, `thresholds` and `populations`. Unsupported dependence, rank loss and missingness. |
| Offline transfer | ebdd9ac | passed | `replay`. Recomputed from originals, same and differing inputs, mandatory diagnostics. |
| Client isolation | 960241c | passed | `consumer`. Two independent receipts, denied and incompatible endpoints, no fallback. |
| Browser exchange | 9f3c4ec | passed | `replay_browser` and `component_browser`. Restricted recipe, bad frames and retained summaries at 320 px. |
| REST and operator policy | ebdd9ac | passed | `interface`, `components` and `reduced_limits`. 64 successful operations. No launch after component removal. |

## Storage, providers and execution

| Area | Revision | Status | Evidence |
| --- | --- | --- | --- |
| HP1 local isolation | ebdd9ac | passed | `canary`, `access`. Scope, worker, export, backup and recovery checks with synthetic values. |
| HP1 external surfaces | ebdd9ac | untested | No live bridge, remote log service, provider secret or deployed service. |
| HP2 session lifecycle | 960241c | passed | `providers` and `provider_access`. Rotation, expiry, withdrawal, restart. Simulated credentials only. |
| HP2 persistent credentials | ebdd9ac | blocked | No verified independent key service. Persistence unavailable. |
| HP3 installation accounting | 960241c | passed | `go test -race ./internal/provider`. Metadata, transfers, bytes, lower limits and zero-cost paths. |
| HP4 provider contention | 960241c | passed | Provider tests and `provider_access`. Races, delays, partial reads, repeated attempts, uncertain debits. |
| HP5 preservation | ebdd9ac | passed | `recovery`, `reduced_limits` and catalogue tests. Reservations, expiry, cleanup and controls after restore. |
| Temporary deadlines | 9c85325 | passed | `retention_policy`. Tightening a policy preserves earlier deadlines, reports due bytes once and leaves saved research available. |
| HP6 small service | 67db522 | passed | [Disconnected Docker rehearsal](evidence/disconnected.md#after-the-rare-probability-correction). A–C, overload, width and vector limits, replacements, migration and post-rollback replay. |
| Interruption boundaries | 890a5cf | passed | `fault_binary.py`. 128 write points, eight migration stops, ten snapshot and restore stops. |
| Catalogue integrity | ebdd9ac | passed | `damage` and `TestPrivatePaths`. Six schema changes, 25 link failures and 12 file layouts. |
| Migration across formats | 0d58338 | passed | `upgrade` from ea834f9. Previous receipts, incompatible schema refusal and rollback. |
| Repeated software builds | 67db522 | passed | [Two clean builds](evidence/rebuild.md) on the same macOS arm64 machine. Binary, archive, inventory, provenance and checksums identical. Wrong build rejected. |
| Catalogue runtime | ebdd9ac | passed | `sqlite-info` in an emulated Linux amd64 process. Full [build checks](operations/local.md#check-the-catalogue-build) separately on macOS arm64 and Linux arm64. |
| Native Apple silicon | 960241c | passed | Clean checkout on a 16 GiB M1 Pro. Local build, offline archive, browser, isolation and package tests. |
| Native Linux amd64 | 184f487 | passed | [Branch checks](https://github.com/sezeryavuz/lite-compute/actions/runs/49163314594) on a standard GitHub runner including the offline container rehearsal. Hardware qualification still open. |
| Linux arm64 guest | 8475394 | passed | Disconnected Docker contracts for `rare_events`, `secondary`, `ordinal`, `comparisons` and `stages`. Numerical checks for ties and exact allocations. |
| Cold and idle measurements | 184f487 | passed | [Guest observations](evidence/performance.md#cold-starts). Twenty launches. Five-minute idle trial with one process, 32,391,168 bytes RSS and 0.042% CPU. |
| Repeated A to C | a365502 | passed | [Timing observations](evidence/performance.md#repeat-after-the-solver-correction). Two platforms, six cases, one warm-up and 30 trials each. |
| Disk spill | f301b41 | passed | [Out-of-core trials](evidence/performance.md#out-of-core-operations). 1.5 million rows and three 10 million row trials. |
| One GiB administration | ebdd9ac | passed | [Upgrade and recovery times](evidence/performance.md#format-2-and-one-gib-of-uploads). Two local binaries. |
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
