# Development evidence

Each row covers the stated experiment at the named Git commit. A passing
example does not clear a release gate. The methods, artifacts and deployment
remain under review. Unmeasured targets stay open.

| Experiment | Revision | Status | Reproduction and limits |
| --- | --- | --- | --- |
| Exact motion | 4ece2bd | passed | Independent rational fit, nine digests, both corrections and exclusion masks in `tests/science/independent.py` and `tests/contract/motion.py` |
| Browser | cf9f5a4 | passed | `tests/contract/browser.py` imported, inspected, fitted and replayed three examples in separate macOS arm64 libraries |
| Typed sources | d752921 | passed | `formats.py` and `transform.py` on macOS and Linux arm64. Five readers, 18 negative parser cases, grouping, joins, reshape, upstream withdrawal |
| Descriptions and mathematics | 5521fd1 | passed | `domain.py` and `math_checks.py` with frozen references, including NumAcc4, six distribution families and four operations each |
| Inference | 5521fd1 | passed | `comparisons.py` and `models.py` with R 4.6.2 vectors, all 120,000 factorial rows, last-row edit, rescaling, HC3, Norris, Longley and AtmWtAg |
| Post-hoc inference | 5521fd1 | failed | [Nine differences](methods/discrepancies.md). Both procedures are unavailable. Tests for the holds passed |
| Larger-than-buffer operations | ece519e | untested for release | One exploratory laptop run with the later spill harness. Source 390,000,070 bytes, 76.49 s validation, 0.50 s grouping, 54.99 s sorting, 308,483,539 peak scratch bytes, 1,147,072 spill bytes. No remaining scratch entries |
| Client disclosure | 4ef14fa | passed | `consumer.py` runs a standalone reader, checks scoped summaries, twenty retries, expired access and incompatible or unavailable endpoints |
| HP1 credential isolation | a30fe82 | untested in full | Simulated owner scoping and form clearing passed. Full cross-surface canary review pending |
| HP2 lifecycle | a30fe82 | blocked | Simulated rotation, disconnect and restart passed. No verified separate key store, so persistent credentials are unavailable |
| HP3 accounting | a30fe82 | passed for simulation | `go test -race ./internal/provider`, shared metadata and file windows, two 64 MiB streams, failed reads and tighter limits |
| HP4 reconciliation | 4ef14fa | untested in full | Race, cooldown and restart checks passed. Repeated requests reuse target IDs or return a reconciliation response |
| HP5 capacity | dc5764a | passed for tested cases | `go test -race ./internal/catalog` and `recovery.py`. Thresholds, expiry, stale previews, policy preservation, ledger protection and migration rollback |
| HP6 local simulation | ba38ad6 | passed for one REST trial | [Container measurements](evidence/hosted-arm64.json) with harness be0986e. No egress, queue rejection, cancellation, two replacements, failed schema check and three matching restores |
| Hosted performance | ba38ad6 | untested in full | Controlled repetitions, wide tables, browser footprint and an administration drill require separate evidence |
| Native sandbox | f668efc | passed on tested hosts | Startup probes and `go test ./internal/runner` on macOS arm64, Linux arm64 probe in Docker. Native Linux amd64 still outstanding |
| Docker cross-build | df7ea50 | passed | Linux amd64 image assembled on an arm64 host. Execution is a separate gate |
| Clean acquisition | 95821d0 | passed | Standalone macOS arm64 clone, `python3 -B packaging/install.py` |
| Offline archives | df7ea50 | passed | Two standalone macOS arm64 builds with identical archive, SBOM and provenance bytes. Archive 57,117,121 bytes, installed 173,554,345. Both unpacked copies passed the probe and motion replay |
| Independent science review | ba38ad6 | blocked | Discrepancies and signatures outstanding |
| Security and rights review | ba38ad6 | blocked | Independent reviewers and confidential reporting configuration required |
| Release | ba38ad6 | blocked | No approval, tag, signature, publication or live validation |
| Extensions | ba38ad6 | blocked | Require a cleared core and component-specific evidence. No optional worker or external bridge is enabled |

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
