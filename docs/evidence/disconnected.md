# Offline browser and service recovery

These observations used the [isolated Linux arm64 setup](performance.md).
The old service was `a365502865d3f4b7e1730a3c41b4c2b7fbaa3604`. The update
was `8d5f2e7c14511f16e61c77394124d78c1f4d82cf`. Their local image manifest
digests appear in the first row of the [REST series](hosted-8d5f2e7.jsonl).
The updated image had 92,903,867 bytes of compressed OCI layers by manifest
and an exported Docker archive of 92,918,784 bytes. Docker reported a
381,364,057 byte image size. The empty mounted library held 98,304 bytes.

## Service measurements

The authenticated REST client shared a network namespace containing only
loopback. Initial readiness took 0.607 s. The test exercised 125,000 and
125,001 design rows, one million cells and 128 input columns. A saturated
queue had one running and four waiting. Twenty identical submissions
returned one job. Cancellation took 0.007 s to acknowledge and 0.009 s to
stop. An interruption while busy produced a failed attempt without a result
and four queued tasks were revalidated. The first restart took 0.653 s.

After backup the second replacement used the updated service. The 2.035 s
interval included the 126,753,198 byte backup and rejection of a wrong
library identity. The script verified all three saved run hashes on the new
build. After a withdrawal and deliberately incompatible schema change the
old service refused startup. Recovery with restored data and current
controls took 1.701 s after service stop. The withdrawal still applied.
Fresh motion, assay and factorial replays took 0.055, 2.139 and 4.747 s.
The four measured service lifetimes covered 40.785 s and 36.898 CPU-seconds.
Time-weighted cgroup memory averaged 93,515,095 bytes and peaked at
239,054,848. The raw records separate scratch, staging, journal, objects
and catalogue. Snapshot storage is additional.

## Browser runs

A disposable local TLS gateway pinned a new temporary public key for each
browser process. It forwarded requests only to the service through loopback.
Chromium and ChromeDriver 158.0.8127.107 came from signature-checked Alpine
packages in the VM. Both ran as an unprivileged user. No browsers or client
libraries were added to the runtime. Browser timings include control
interaction, rendering, server validation and the saved fit. Replay includes
the file chooser, local integrity checks, fresh import and a fresh fit.
The scope excludes human reading time. The browser and gateway ran outside
the service cgroup.

| Trial | Initial A / B / C (s) | After restore A / B / C (s) | Service peak (bytes) | Driver and browser peak summed RSS (bytes) |
| --- | --- | --- | ---: | ---: |
| [Old, update, old](browser-rollback-a365502.jsonl) | 0.792 / 3.057 / 5.056 | 0.514 / 2.816 / 5.639 | 166,297,600 | 1,115,533,312 |
| [Updated build throughout](browser-8d5f2e7.jsonl) | 0.821 / 3.168 / 5.284 | 0.592 / 2.950 / 5.755 | 220,344,320 | 1,102,565,376 |

Each browser used a fresh profile after restore. Every replay returned an
exact match with the original core digest and population. The provider ledger
showed zero metadata requests and transfers. Browser RSS includes duplicate
shared pages. The separate browser machine's physical memory was not measured.
In the second trial the service used 16.725 CPU-seconds in 26.153 s. Average
memory was 79,376,378 bytes. The gateway counted 21,757,606 response body
bytes through export and 421,443 on return. These are local payloads, excluding
headers, retransmission and TLS overhead. Paid network use was zero.

The first driver setup could not start with a long temporary socket path.
The next two sessions stopped on a virtual graphics process failure, reproduced
on a separate empty form. Shortening the path and disabling GPU rendering
allowed the unprivileged browser to run with its sandbox. A fourth trial
timed out on an intentionally collapsed settings control. The harness now
waits for the visible provider heading. The table shows the two subsequent
successful trials. Neither establishes a timing distribution.

## Repeat in a disposable VM

Use the harness at `e3eefa0`, a dedicated Linux VM with Docker, cgroup v2,
`nsenter`, Python 3.12+, OpenSSL and matching Chromium and ChromeDriver.
Acquire and verify these separately before testing. Use a fresh private
disk as described in [resource trials](performance.md). The browser
command needs a dedicated throwaway VM with no private data, an unused
UID and GID 65533, and VM administrator access to enter the disconnected
test namespace. It binds the local test gateway and drops privileges before
reading any study input. Never use an operator workstation as that VM.
Build both images from clean child archives at the named revisions.
Use an explicit tag for each. Run in the harness checkout inside the VM.

```sh
export LC_DISPOSABLE_STORAGE=/study/lite-compute-dev
export LC_PRIOR_IMAGE=lite-compute-dev:reference
LC_HOSTED_FULL=1 python3 -B tests/performance/hosted.py lite-compute-dev:arm64
LC_ISOLATED_VM=1 python3 -B tests/performance/browser_host.py lite-compute-dev:arm64
unset LC_PRIOR_IMAGE
LC_ISOLATED_VM=1 python3 -B tests/performance/browser_host.py lite-compute-dev:arm64
```

Inspect the emitted JSON locally for errors or unexpected fields before
archiving. These files use sorted keys and omit unset replay states on
initial runs. Preserve the original errors, hardware details and any
skipped assertions in the handoff. No provider or platform acceptance
traffic was involved.

## amd64 runner trial

The [branch check](https://github.com/sezeryavuz/lite-compute/actions/runs/49126863736)
ran on a standard GitHub-hosted Ubuntu 24.04.5 amd64 runner for
`dc4e9a01232cfe9cc011baf97f37b471dd9a5f86`. The service, including its
workers, used the same CPU, cgroup and no-network Docker limits. Readiness
took 0.862 s. The trial checked the 125,000-row design boundary, width 128,
one million cells and 20 repeated submissions under saturation. Cancellation
was acknowledged in 0.0033 s and completed in 0.0059 s. Four queued jobs
were revalidated. Two replacements took 0.986 s and 2.286 s. The second
interval included backup (124,664,101 bytes, 0.642 s). Rollback to the
restored library took 2.368 s. Fresh A, B and C replays took 0.053, 3.209
and 6.294 s. Cgroup memory peaked at 228,954,112 bytes. The four active
service windows used 51.463 CPU-seconds in 56.179 seconds. The runner
had additional free space. The bounded-disk trial above used the arm64 VM.

Outside Docker, the native installation passed sandbox and limit-file
checks. Browser time through the original fits was 4.407, 3.994 and 6.812
seconds. The unsigned archive occupied 97,037,215 bytes and expanded to
295,102,550 bytes. These are single trial results from CI. Repeated
reference hardware measurements and distribution review remain open.

## Rerun on the updated numerical runtime

The [service](hosted-559e6dc.jsonl) and [browser](browser-559e6dc.jsonl)
series used the same image throughout both replacements and rollback.
Revision `559e6dcbe4f74095f64a4c613e2d5e038475c439` produced local arm64
image `sha256:dae6cd3f7f2ae457be2270e5c4db0411a68b8427f66b308f687f217483390659`.
This isolates restart and storage recovery from method retirement. REST
readiness took 0.619 s. Cancellation took 0.080 s to acknowledge and 0.096 s
to stop during the retry test. All four waiting jobs were revalidated.
Replacement took 1.150 and 2.111 s including a 126,753,626 byte backup in
the second interval. Recovery took 2.655 s. Measured peak and average
cgroup memory were 239,403,008 and 91,826,416 bytes. The service and workers
used 42.490 CPU-seconds during 48.128 s of observation.

The first gateway dropped the asynchronous validation preference and the
driver timed out waiting for a version preview. With the header preserved,
three schema jobs per browser session returned HTTP 202. End-to-end
A, B and C times were 0.831, 3.292 and 5.989 s. After restore the fresh
replays took 0.595, 2.954 and 6.185 s, matching every original digest.
Gateway response payloads totaled 22,226,063 and 814,642 bytes across the
two sessions. The service peaked at 166,998,016 bytes in this separate
experiment. Peak driver and browser RSS was 1,099,644,928 bytes.

## Format 2 recovery

The [REST evidence](hosted-6acc320.jsonl) uses the harness at `6acc320`
and two Linux arm64 images at `559e6dc` and `6acc320`, in that order. Use
the disconnected VM steps above and the earlier image as `LC_PRIOR_IMAGE`.
Every service ran with one CPU and a 1 GiB cgroup limit. The four service
lifetimes totalled 59.005 s and 54.163 CPU-seconds. Time-weighted memory
averaged 129,993,971 bytes and reached 317,931,520 bytes including workers.
The trial included the 125,000-row design boundary, width checks and
20 retries against a saturated queue. Cancellation was acknowledged in
0.00458 s and stopped in 0.00841 s. Four queued tasks were revalidated.

Initial readiness took 0.675 s. Replacement took 0.816 s and 2.890 s.
The second interval includes a 126,753,626 byte backup, a wrong-library
refusal and a migration with an additional verified snapshot. Each
original result was readable. A–C had identical numerical estimates and
scientific digests. The first replay identified changes to the parser,
transformation and calculation implementations in B, and parser and
calculation in C. Each second replay matched the new computation exactly.
Rollback after withdrawal and an incompatible schema took 2.263 s from
stop. The old binary used its matching snapshot and retained the withdrawal.
Three exact replays took 0.086, 2.413 and 4.602 s.

The [browser evidence](browser-6acc320.jsonl) used the same `6acc320`
image throughout. Initial A–C runs took 0.744, 3.347 and 5.731 s. A new
browser after restore replayed all three in 0.575, 2.972 and 6.266 s.
Both profiles reported zero errors. The service peaked at 306,302,976
bytes. The separate local browser and driver reached 1,123,090,432
summed RSS bytes. These single trials measure recovery in a local VM.

The [two-image browser drill](browser-upgrade-6acc320.jsonl) used harness
`c06af4e` with the same prior and updated images as the REST trial.
The earlier build created each export and the restored earlier build
replayed it. The middle build migrated the library and checked the provider
balance. The migration verified 22,026,307 bytes in 0.294 s. The old
service became ready in 0.709 s after restore began. Fresh browser
replays took 0.591, 2.973 and 5.984 s. All three sets of core digests
matched their pre-upgrade results.

## Storage pressure and coordinator recovery

The [service log](hosted-8a38690.jsonl) follows a format 1 library on
`559e6dc` through the update to `8a38690` and back to its previous image
and snapshot. The two replacements took 0.836 and 2.780 s. Migration
verified 126,750,051 bytes in 0.873 s. The second interval included
a 126,753,626-byte backup. Rollback took 1.784 s. Readback of the three
saved results matched. On recomputation with the new binary the parser
and numerical implementation digests changed for B and C. B also used
a new preparation implementation. The earlier executable reproduced
the three original studies on the restored data.

The four process lifetimes took 56.933 s in total, using 52.679 CPU
seconds. The duration-weighted mean cgroup memory reading was 91,088,279
bytes. The largest cgroup peak was 234,242,048 bytes. The saturated queue
held one active and four waiting jobs. Twenty equivalent submissions
produced one attempt. Cancellation took 0.006 s for acknowledgement
and 0.010 s to reach the terminal state.

The [separate browser drill](browser-upgrade-8a38690.jsonl) ran the same
two images. A, B and C took 0.837, 3.353 and 7.557 s. The browser recorded
zero errors. After restoring the prior binary and snapshot, a fresh
browser replayed all three with the original core digests in 0.590, 3.063
and 6.264 s. Maximum service cgroup memory was 168,955,904 bytes and
the separate browser and driver reached 1,113,812,992 summed RSS bytes.
These are local single-trial observations. They exclude external transfer,
billing, real ingress and platform restarts.

## Catalogue and snapshot changes

The [two-build service trial](hosted-ebdd9ac.jsonl) started on `559e6dc`,
opened the library on `ebdd9ac` and restored the old build and its data.
Before the upgrade, the first replacement took 0.728 s. The second took
2.753 s including a 126,753,626-byte backup. Migration checked 126,750,051
bytes in 0.777 s. The stored results remained identical. Replay with the
updated build reproduced the numerical results and identified the changed
parser and method implementations for B and C and the transformation for B.
Rollback took 1.825 s. The four service lifetimes totalled 55.363 s,
51.073 CPU seconds and 90,973,722 bytes of duration-weighted mean cgroup
memory. Peak memory reached 243,191,808 bytes.

In the [two-build browser trial](browser-upgrade-ebdd9ac.jsonl) a fresh
browser on the restored service reproduced all three original digests
in 0.613, 3.121 and 6.284 s, with no errors or provider use. Peak service
memory was 165,535,744 bytes. The browser and driver ran outside the
service cgroup and their summed RSS reached 1,128,316,928 bytes.

The [single-build REST trial](hosted-current-ebdd9ac.jsonl) used `ebdd9ac`
throughout. The empty library held 102,400 bytes. Readiness took 0.573 s.
A, B and C took 0.048, 2.306 and 4.823 s including persistence. The C fit
took 3.924 s. All three core digests matched the earlier studies. Capacity
tests covered the 125,000-row, 128-column and one-million-cell boundaries.
Twenty equivalent requests returned one job. One active job and four queued
jobs filled the service. Cancellation was acknowledged in 0.005 s and
stopped execution in 0.008 s. Restart revalidated all four waiting jobs.

The two replacements took 0.672 and 1.605 s. A 126,956,366-byte backup
took 0.517 s. Recovery took 1.643 s before the fresh A, B and C replays.
Saved data after recovery and replay held 146,886,847 bytes. Separate
scratch, staging and journal peaks reached 27,131,904, 11,272,192 and
53,248 bytes. Over 41.064 s across the four service lifetimes, the CPU
used 37.556 seconds. Mean cgroup memory was 94,869,937 bytes, peak
241,086,464 bytes, with a maximum sampled process tree RSS of 231,104,512
bytes.

In the [browser trial on ebdd9ac](browser-current-ebdd9ac.jsonl),
A, B and C took 0.723, 3.172 and 5.738 s. A fresh browser replayed
the restored data in 0.592, 2.885 and 6.312 s, retaining all three core
digests. No browser errors or provider usage were recorded. Service peak
memory was 169,111,552 bytes, while the separate browser and driver reached
1,085,452,288 bytes of summed RSS. All measurements in this section are
single trials on a disconnected guest.

## Full design and vector boundaries

The [REST drill on `27ba249`](hosted-current-27ba249.jsonl) added
[analytic width checks](../methods/design.md#check-a-full-width-design)
inside the small host. Both the 32-term model and the 16-variable
correlation matrix passed. Expanding either limit by one column failed
before the fit. A norm over 150,000 rows and a covariance matrix with
one million input cells passed. One extra row stopped each job.

The service peaked at 237,789,184 bytes with a mean of 100,293,069 bytes
over 64.404 seconds, using 59.802 CPU seconds. The three studies took
0.053, 2.372 and 4.816 s. C fit in 3.924 s. A full queue acknowledged
cancellation in 0.006 s and stopped within 0.010 s. Replacements took
0.885 and 2.034 s. The backup held 140,394,630 bytes. Recovery took
2.148 s. The [browser drill](browser-current-27ba249.jsonl) reached a
service peak of 168,075,264 bytes. Browser and driver summed RSS reached
1,080,557,568 bytes. The three browser replays all matched after restore.

The [upgrade from `559e6dc`](hosted-27ba249.jsonl) checked 131,440,747 bytes
during migration and restored the earlier image and data in 1.817 s.
The largest service peak was 238,661,632 bytes. In the separate
[browser drill](browser-upgrade-27ba249.jsonl) the three original core
digests matched after recovery with no browser errors. Both drills
are single observations, separate from the repeated workload series.

## After the rare probability correction

The [single-image trial](hosted-current-67db522.jsonl) on `67db522`
started in 0.754 s. A, B and C took 0.207, 5.524 and 6.428 s including
persistence. C fit in 5.238 s. The full width, row, cell and queue
boundaries passed. The service acknowledged cancellation in 0.004 s
and stopped the job in 0.018 s. The next instance revalidated all four
queued jobs. Replacements took 0.935 and 1.806 s. The backup held
140,394,630 bytes. Recovery took 1.823 s before fresh replay.

The four process trees reached 230,998,016 bytes of sampled RSS. Over
73.635 s, the service used 67.262 CPU seconds. The cgroup charged a mean
of 98,898,829 bytes and a maximum of 242,925,568. Independent scratch,
staging and journal peaks reached 27,131,904, 19,857,408 and 45,056 bytes.
The restored library held 160,318,517 saved bytes after replay.

In the [browser trial](browser-current-67db522.jsonl), all three studies
replayed with matching digests after recovery, in 0.625, 3.464 and 6.684 s.
Service peak memory was 167,931,904 bytes. Browser and driver summed RSS
reached 1,081,786,368 bytes separately.

The [two-image trial](hosted-67db522.jsonl) started with `559e6dc`.
Migration verified 131,440,747 bytes. The new service reported changes
in B's parser, transform and method and in C's parser and method.
The matching earlier snapshot and executable took 2.461 s to restore.
Peak service memory was 241,782,784 bytes.
The separate [browser recovery](browser-upgrade-67db522.jsonl) replayed
all three studies with matching digests after rollback and recorded no
browser errors. The service peak was 167,854,080 bytes. The browser and
driver reached 1,141,755,904 bytes of summed RSS. These are four single
trials on a disconnected Linux arm64 guest with no swap.

## When an earlier regression is retired

The [trial on 53a901e](hosted-current-53a901e.jsonl) timed A, B and C
at 0.091, 2.940 and 5.403 s. The C fit took 4.399 s. After 20 identical
submissions returned one job, four more filled the queue. Cancellation
was acknowledged in 0.007 s and stopped work in 0.013 s. Both replacements
passed in 0.988 and 1.894 s. Backup took 0.669 s for 140,394,630 bytes.
Rollback took 2.158 s before replay. Over 69.421 s, the service used
64.366 CPU seconds at a mean cgroup charge of 100,214,696 bytes and
a peak of 240,455,680 bytes. Maximum sampled process tree RSS was
229,515,264 bytes. The [browser](browser-current-53a901e.jsonl) replayed
all three after recovery, with peak service memory of 165,822,464 bytes
and 1,086,918,656 bytes of separate browser and driver RSS.

The [upgrade from 559e6dc](hosted-53a901e.jsonl) checked 101,506,861
bytes in migration. A and B used their original contracts. The new reader
refused to replay the earlier regression. The test selected the replacement
explicitly and checked identical estimates, retained prior results and
a second, matching replay. The design limits ran on the updated solver
after migration. Peak service memory was 263,360,512 bytes. Restore of
the earlier service took 2.319 s. The [separate browser](browser-upgrade-53a901e.jsonl)
replayed A, B and C after rollback in 0.732, 3.300 and 6.440 s, retaining
the original digests. No browser errors occurred. All four trials ran once
on the disconnected guest. None of the three studies used discrete distribution
cutoffs, which need [separate checks](../methods/distributions.md).

## Reviewing changed tests during replacement

In the [965604e rehearsal](hosted-current-965604e.jsonl) A, B and C
took 0.063, 3.160 and 5.741 s. The C fit alone took 4.684 s. The service
returned the same job on 20 submissions. With one active job and four
waiting, cancellation took 0.007 s to acknowledge and 0.012 s to stop.
A new coordinator revalidated the four waiting jobs. Replacements took
0.980 and 2.430 s. Backup took 0.862 s for 140,394,630 bytes. After a
2.609 s rollback all three results matched. The service used 71.076 CPU
seconds in 76.644 s, averaging 103,256,159 bytes with a 237,223,936-byte
cgroup peak. Maximum sampled RSS across processes was 232,566,784 bytes.
Sampled scratch and staging peaks were 27,131,904 and 20,545,536 bytes.
The [browser rehearsal](browser-current-965604e.jsonl) matched all three
core hashes. The service peaked at 165,859,328 bytes. Browser and driver
RSS peaked separately at 1,086,046,208 bytes.

The [migration from 559e6dc](hosted-965604e.jsonl) checked 101,506,861 bytes
and preserved A. The candidate refused replay of both outdated B and C
contracts. The harness explicitly requested replacements. The Welch
degrees of freedom for B moved from 4.999999999999999 to 5. Both satisfy
the analytic reference, but the new estimate, core and summary hashes
are different. C retained its estimates. Replaying the new runs again
matched. The case also verified 125,000 accepted design rows and the
rejection of one more, 32 terms, 16 matrix columns, 150,000 vector rows
and a million cells. Peak cgroup charge was 261,107,712 bytes including
workers. After a 2.530 s rollback, all older core hashes matched again.
[Browser rollback](browser-upgrade-965604e.jsonl) took 1.393 s. The three
replays took 1.011, 3.951 and 7.142 s and reported no browser errors.

Each observation here is a single disconnected Linux arm64 trial. No
deployed service, paid provider or external ingress was involved. The
[one-sample and paired calculation issue](../methods/centering.md#a-unit-left-out-of-the-total)
on this intermediate build affects separate methods from A, B and C.

## A second check on coefficient probabilities

The `8463f08` Linux arm64 image used manifest
`767c88a51e42c51b0f765be22080e15eb5c8f36de3a22e661d7d51b72a9705db`.
The client at `a0d0526` includes the [three tail checks](../methods/factorial.md#verifying-underflow-during-an-upgrade).
Each of the following four trials ran once. They use a separate isolated
browser and client and the small service profile. A and B are Motion
and Assay. C uses all 120,000 Factorial rows.

| REST trial | A / B / C (s) | C fit (s) | Peak / mean cgroup bytes | CPU / elapsed (s) | Replacement 1 / 2 (s) | Rollback (s) |
| --- | --- | ---: | --- | --- | --- | ---: |
| [Current throughout](hosted-current-8463f08.jsonl) | 0.073 / 4.167 / 5.421 | 4.273 | 229,892,096 / 98,992,914 | 79.102 / 87.156 | 1.830 / 3.409 | 3.350 |
| [From 559e6dc](hosted-8463f08.jsonl) | 0.094 / 3.187 / 5.661 | 4.564 | 266,690,560 / 110,747,744 | 102.099 / 110.119 | 1.151 / 3.041 | 2.887 |

Initial timings use the first build in each row. Each trial returned one
job for 20 duplicate submissions, filled one active and four waiting
positions, refused further work and recovered all four queued jobs.
Cancellation took at most 0.038 s to acknowledge and 0.053 s to stop.
The updated service accepted 125,000 design rows and refused one more.
It also checked the one-million-cell boundary, 128 source columns, 32
design terms, 16 matrix columns and 150,000 vector entries. The migration
verified 101,506,861 bytes. The replacements preserved the original
receipts. Old methods required explicit replacement during the upgrade.
All three original studies replayed exactly after rollback.

| Storage and memory (bytes) | Current | From 559e6dc |
| --- | ---: | ---: |
| Saved after rollback and replay | 160,318,517 | 121,428,297 |
| Backup | 140,394,630 | 101,509,802 |
| Sampled peak process tree RSS | 222,965,760 | 219,836,416 |
| Peak sampled scratch | 26,116,096 | 26,116,096 |
| Peak sampled staging | 20,545,536 | 19,857,408 |
| Peak sampled catalogue journal | 57,344 | 61,440 |

| Browser trial | Initial A / B / C (s) | Fresh replay A / B / C (s) | Service peak bytes | Browser and driver peak RSS bytes |
| --- | --- | --- | ---: | ---: |
| [Current throughout](browser-current-8463f08.jsonl) | 1.451 / 5.908 / 6.147 | 1.374 / 4.844 / 15.431 | 159,682,560 | 1,085,952,000 |
| [From 559e6dc](browser-upgrade-8463f08.jsonl) | 1.503 / 4.680 / 8.809 | 1.088 / 4.565 / 9.121 | 168,353,792 | 1,127,788,544 |

With the current build, startup through all three browser exports took
20.880 s. The gateway sent 22,364,520 response body bytes during this part
and 1,106,999 during replay. Both browser trials reported no client
errors and the same core digests and counts as REST. All transfer here
was local. Browser memory is outside the service cap.

## Runtime location

A Linux arm64 build of `1af6b65` could not complete `probe` when the
installed runtime came directly from a read-only macOS directory shared
with Docker Desktop. This trial used Docker 29.4.3, LinuxKit 6.12.76
and Landlock ABI 6. The diagnostic worker reported denied reads for
standard library files including `uuid.py`. The service refused startup.
The observation does not isolate a particular kernel or filesystem bug.
An earlier manual test directory had a stray build source and the
inventory correctly refused it. An attempted volume copy then ran out
of space before startup. Neither attempt exercised an import.

With the same build and a separate Linux tmpfs copy of the runtime,
the ordinary probe succeeded. These are local tests on one CPU with
1 GiB of memory, no network, no added capabilities, a read-only base
filesystem and an unprivileged process. The Linux executable SHA-256
was `4c8df3799199ba3fe8283e5fe1cbedc4d252418241bfa526e8c9015103bbd011`.
The two motion runs including same-key retries took 0.137 and 0.073 s.
Fresh replays took 0.044 and 0.046 s. A stalled upload stopped on expiry
in 2.155 s and service shutdown during an upload took 0.613 s. The
distribution checks matched all 463 values in `scaled_inputs` and all
seven cutoffs and two refusals in `tiny_f`. Use the built image and
validate the service again on the actual host.

## Interrupted source intake

On Linux, `37388cc` synchronizes private staging writes after each full
32 MiB window. The kernel can reclaim the completed ranges. Advice to
release them can be ignored, so neither admission nor publication relies
on a specific memory saving. The final file and directory syncs remain
required. On Linux arm64, each of two catalogue test runs passed 19
cases with a 512 MiB or 1 GiB cgroup and a 3,500 MiB tmpfs. These include
a failed write-back and an unaligned 65 MiB plus 17 byte input with a
separately computed SHA-256. A preliminary 220 MiB tmpfs was too small
to initialize the hosted profile. Three tests stopped at admission.

Run `python3 -B tests/contract/upload_crash.py ./litecompute` in a
disposable environment. It kills a stock coordinator after 33 or 65 MiB
of a 66 MiB upload, checks the surviving prefix, expects HTTP 409 for
the same uncertain request and verifies cleanup after expiry. A new
request must save all 66 MiB. The earlier study must still replay and
export byte for byte. Both cut points passed on Linux arm64 at `1af6b65`
and on macOS arm64 at `75c6f78`. This checks process loss only. A power
interruption or physical disk failure requires separate testing.

## Three disconnected services on standard runners

The [observations](runner-8463f08.jsonl) correspond to separate jobs
on GitHub-hosted Ubuntu 24.04 amd64 for the development head
`8463f08bfdd2a05c97f818a004cbf775417d58d4`. Each row records the run,
job, actual checkout, tree, local Docker image ID, four sets of service
resource counters and the synthetic trial results. The branch run built
the head itself. Both draft runs built GitHub's test merge
`e764d30e31a163c56463e4db1d778925e8e84c2e`. Its parents were the unchanged
base and that branch head. The GitHub commit API and local Git both reported
tree `a34e01e46d06439706ffc464fa55f11360f05007`. The same tree can have
different binary build IDs because they include the commit ID.
These runners had more than 82 GiB of
free disk at the final observation. The restricted disk experiment is
the separate Linux arm64 trial above.

| Job | Ready (s) | C fit (s) | Replacements (s) | Rollback (s) | Peak bytes | Mean bytes | CPU s / elapsed s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49194428970/job/151336932697) | 0.788 | 4.165 | 0.966, 2.878 | 2.967 | 221,794,304 | 89,457,617 | 66.497 / 72.968 |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49194432414/job/151336944149) | 0.682 | 3.546 | 0.789, 1.741 | 1.831 | 220,549,120 | 89,660,325 | 58.414 / 62.382 |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49194440973/job/151336972789) | 0.761 | 3.934 | 0.910, 2.985 | 3.069 | 219,430,912 | 89,141,217 | 62.055 / 68.800 |

Mean memory weights each service interval by its duration. The service
cgroup includes workers. Client memory is separate. All three jobs
enforced the shape and slot limits and revalidated four waiting jobs
after 20 duplicate submissions. Cancellation stopped the active job
in at most 0.043 s. Each backup contained 138,304,359 bytes. Backup
time is included in the second replacement. After rollback and replay,
the service reported 157,808,070 saved bytes and zero remaining scratch,
staging and reservations.

Within this set of amd64 trials every study had the same core digest
across jobs and each no-cache replay reproduced its original. Comparing
against Linux arm64, only Motion had the same digest. Assay and Factorial
need separate [field comparisons](exchange.md#compare-a-later-build-with-apple-silicon).
Matching summary estimates do not establish identical results. The job
image IDs also differ. No image reproducibility or deployed service
claim follows from these tests.

Run `python3 -IB tests/maintenance/evidence.py` to recheck the observations.
The verifier rejects incomplete trials, duplicate job IDs, missing
readbacks, excessive memory, changed study digests and incomplete cleanup.

## Building and running without an external network

The first [disconnected build](rebuild.md#disconnected-container-builds)
of `15bdf02` ran on a Linux arm64 guest without an external network
device. The service and client shared an isolated loopback namespace
with the same limits as above. The service ran as UID 65532 with one
CPU and 1 GiB. The ext4 volume started with 3,149,816 KiB available.
The client, browser and Docker daemon were outside the service cgroup.
The upgrade cases started and ended on `559e6dc` with a verified backup.

| Trial | Ready (s) | Replacements or update (s) | Restore to ready (s) | Peak service bytes | CPU s / elapsed s |
| --- | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-15bdf02.jsonl) | 0.701 | 0.890, 1.728 | 1.779 | 231,247,872 | 61.152 / 65.949 |
| [REST with migration](hosted-15bdf02.jsonl) | 0.701 | 1.243, 2.544 | 1.701 | 271,511,552 | 83.807 / 89.046 |
| [Browser](browser-current-15bdf02.jsonl) | 0.838 | 0.606 | 0.947 | 158,466,048 | 17.518 / 28.912 |
| [Browser with migration](browser-upgrade-15bdf02.jsonl) | 0.842 | 0.799 | 0.783 | 166,445,056 | 17.517 / 28.524 |

In the first test the balanced fit took 3.957 s. The design limit
admitted 125,000 rows. The next row was refused. Twenty submissions
of the same request left one active job and four independently queued
jobs. Cancellation took 0.024 s to acknowledge and 0.030 s to stop.
Peak worker RSS was 194,658,304 bytes. Scratch reached 26,116,096
bytes, staging 19,857,408 bytes, the journal 53,248 bytes and the
object store 160,018,432 bytes. These are separate maxima. The
140,394,630-byte backup took 0.581 s. The client rechecked all three
study identities after both replacements and replayed them after
rollback. Each browser trial also read and replayed all three. Start
through initial exports took 14.140 s and 14.260 s. Browser process
RSS reached 1,118,146,560 bytes in the migration case. Do not count a
desktop browser as a service worker.

A separate two-library comparison tried to start its second library
with a full synthetic export already on the constrained filesystem.
This left less than 3 GiB free. Initialization was refused. A repeat
using a separate 64 MiB temporary client mount for the exported files
passed on the same image. Both library initializations retained their
original free-space requirement. The [comparison](exchange.md#compare-a-later-build-with-apple-silicon)
also rejected a changed last residual.

## Sampling service lifetimes during a replacement

These four tests used build `a20f77f20ff685335e5eec6be4e4065c8e634ce8`
in the disconnected Linux arm64 VM. BuildKit used only local inputs and
the image passed its startup probe. Its Docker ID was
`a96464d4962632d6527e53b2e430ffe6fe2b8d75882d0c897d26b11d9f50a76a`.
The migration started and ended on the earlier `559e6dc` image. The
disposable data disk had 3,225,411,584 bytes available at the start.
There was no swap. Each service had one CPU, 72 tasks and 1 GiB of
memory including workers under cgroup v2.

The [meter](../../tests/performance/service_meter.py) checks the running
container ID and limits at both ends of each window. It sums changes
in CPU time between samples and reports launch CPU separately. Mean memory
and disk weight each observation by the time to the next. Disk counts file
blocks in the object store, catalogue, rollback journal, staging and scratch.
Independent peaks need not coincide. The sampler can miss short transients.
The cgroup high-water mark includes time before the first sample.

| Path | Lifetimes | Samples | Elapsed s | CPU s | Earlier CPU s | Mean memory bytes | Peak cgroup bytes | Mean tracked disk bytes | Simultaneous disk peak bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST, same format](hosted-current-a20f77f.jsonl) | 4 | 2,197 | 71.560 | 65.852 | 0.229 | 103,701,002 | 229,027,840 | 65,068,264 | 169,119,744 |
| [REST, migration](hosted-a20f77f.jsonl) | 4 | 2,818 | 96.202 | 89.628 | 0.583 | 112,538,950 | 268,980,224 | 113,982,222 | 212,705,280 |
| [Browser, same format](browser-current-a20f77f.jsonl) | 3 | 1,120 | 28.999 | 17.294 | 0.184 | 50,642,567 | 159,883,264 | 15,625,295 | 47,796,224 |
| [Browser, migration](browser-upgrade-a20f77f.jsonl) | 3 | 1,150 | 30.537 | 18.928 | 0.191 | 53,279,030 | 167,710,720 | 16,531,591 | 53,809,152 |

Run `python3 -B tests/performance/report.py docs/evidence/*a20f77f.jsonl`
with the interval checker from `bdc704b` or later. The longest sample gap
was 183.30 ms. The measurement stops before requesting shutdown. It
excludes downtime, the independent client, storage for the test generator,
separate backup files and the work of the backup and migration processes.
No sample stands in for metered hosting usage.

The REST trials covered 125,000 design rows, refusal at 125,001, the
one-million-cell and 128-column boundaries, 20 identical submissions,
one active task and four waiting. Cancellation took at most 8.70 ms to
acknowledge and 14.53 ms to stop. Each interruption revalidated four tasks.
Across these two runs worker high water reached 194,805,760 bytes,
scratch 26,116,096 bytes, staging 20,545,536 bytes and journal 65,536 bytes.

| REST path | First replacement s | Backup bytes | Backup s | Second replacement including backup s | Rollback s | Replay A / B / C s |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Same format | 0.964 | 140,394,630 | 0.766 | 2.203 | 2.123 | 0.061 / 2.358 / 4.791 |
| Migration | 0.920 | 101,509,802 | 0.626 | 4.984 | 2.123 | 0.047 / 2.186 / 5.080 |

Each fresh browser after restore matched all three initial results exactly.
The first journey through export took 14.276 s and 14.476 s, respectively.
The driver and browser used up to 1,086,775,296 and 1,119,404,032 bytes
of summed RSS outside the service. Combined initial and replay response
bodies were 23,353,924 and 23,069,032 bytes. Protocol overhead and real
network egress were outside this experiment.

## Replacement after the regression scale correction

On Linux arm64, a build of `796909d` from the verified offline archives
produced Docker ID
`f7c57a63b2de688db3d84b3e08dda93d7f72a42dab674c4a15afd5e1c0b347db`.
It passed the startup probe. The four tests used the same measurement
protocol as above. The guest had no external network interface or swap.
There were 3,225,411,584 bytes available on the disposable disk before
the trial. Each service had one CPU, a 1 GiB memory ceiling and a
72-task ceiling. The migration path began and ended on `559e6dc`.
The host also ran other tests.

| Path | Lifetimes | Samples | Elapsed s | CPU s | Earlier CPU s | Mean memory bytes | Peak cgroup bytes | Mean tracked disk bytes | Simultaneous disk peak bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST, same format](hosted-current-796909d.jsonl) | 4 | 2,057 | 63.741 | 58.701 | 0.250 | 100,958,355 | 226,435,072 | 67,129,538 | 183,341,056 |
| [REST, migration](hosted-796909d.jsonl) | 4 | 2,789 | 93.931 | 86.017 | 0.260 | 109,560,320 | 260,988,928 | 115,546,025 | 212,705,280 |
| [Browser, same format](browser-current-796909d.jsonl) | 3 | 1,065 | 27.462 | 15.868 | 0.167 | 50,704,438 | 157,360,128 | 15,389,660 | 66,965,504 |
| [Browser, migration](browser-upgrade-796909d.jsonl) | 3 | 1,070 | 27.381 | 16.683 | 0.169 | 53,906,411 | 167,149,568 | 16,151,385 | 48,402,432 |

Run `python3 -B tests/performance/report.py docs/evidence/browser*-796909d.jsonl docs/evidence/hosted*-796909d.jsonl`
on these four records. The longest interval between samples was 78.96 ms
or less. The largest worker reading was 194,019,328 bytes. Scratch reached
26,116,096 bytes, staging 20,545,536 bytes and journal 57,344 bytes.
Separate backup storage and the independent client are outside these totals.

Both REST runs checked the 125,000 and 125,001 row cases, 128 columns,
one million cells, 20 duplicate submissions, one active job and four
queued jobs. Acknowledging cancellation took at most 7.12 ms. Execution
stopped in at most 11.23 ms. Each interrupted service revalidated four jobs.

| REST path | First replacement s | Backup bytes | Backup s | Second replacement including backup s | Rollback s | Replay A / B / C s |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Same format | 0.761 | 140,394,630 | 0.757 | 2.273 | 1.928 | 0.062 / 2.244 / 4.855 |
| Migration | 0.830 | 101,509,802 | 0.595 | 2.857 | 1.918 | 0.051 / 2.189 / 4.691 |

The browser took 13.925 s and 13.432 s respectively from startup through
export. In a fresh browser after rollback, Motion, Assay and Factorial
each replayed exactly. The combined response bodies before and after
rollback totalled 23,342,520 and 23,043,761 bytes. The browser and driver
had separate summed RSS peaks of 1,079,246,848 and 1,095,917,568 bytes.
These client measurements include possible shared memory. The figures
exclude network overhead and provide no live hosting evidence.

## Recovery on the new regression implementation

These [three amd64 trials](runner-e48b687.jsonl) used one CPU and a 1 GiB
memory cap per disconnected service. They ran on standard GitHub-hosted
Ubuntu runners. The first built `e48b687`. The two draft events built the
test merge `d76355c` with the same tree. The underlying disk had more than
80 GiB free. The separate constrained arm64 measurements above still apply
only to their own builds.

| Job | Ready s | Assay s | Factorial fit s | Replacements s | Rollback s | Cgroup peak bytes | Sample mean bytes | CPU s / sampled s |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| [Push](https://github.com/sezeryavuz/lite-compute/actions/runs/49212219788/job/151394318188) | 0.705 | 2.702 | 3.706 | 0.834, 2.686 | 2.725 | 220,151,808 | 89,163,614 | 58.006 / 63.792 |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49212223488/job/151394329518) | 1.116 | 3.026 | 3.938 | 1.250, 2.940 | 3.452 | 220,684,288 | 88,122,156 | 62.184 / 71.260 |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49212229998/job/151394350541) | 0.898 | 3.779 | 5.160 | 1.070, 3.243 | 3.330 | 220,909,568 | 90,044,883 | 81.031 / 88.289 |

Each trial covered four service lifetimes. Counters before sampling
accounted for an additional 0.266 to 0.343 CPU seconds per trial.
Service totals exclude the client, backup process and Docker daemon.
Every trial checked the width and design limits, 20 duplicates, one
active and four queued jobs, four revalidated jobs and all three replays.
The longest cancellation took 14.07 ms to acknowledge and 32.85 ms to
stop. Saved bytes rose from 21,640,234 after the three studies to
157,808,070 after the capacity and recovery tests. The 138,304,359-byte
backup took at most 1.507 s. At the final read scratch, staging and
reservations were empty. These are individual runs, outside the
repeated workload series.

Run `python3 -IB tests/maintenance/evidence.py` to review the archived
counters. See [cross-system estimates](exchange.md#comparing-the-same-estimates-after-the-method-change)
for the comparison with independent expectations.

## Recovery with full diagnostic navigation

Four trials exercised `4a083817ccb887bf202183445d74613e15b21148` on
Linux arm64. The image was built from the archived checkout using the
offline inputs, native guest storage and a disconnected builder. Its
manifest SHA-256 was `6056f354fb6a80d45fadf529f5d6cfab7545735e3d68a24b050f7cff94b786b4`.
The same-format tests used it throughout. The two migration trials started
and rolled back at `559e6dc`. All runs used one CPU, a 1 GiB service
cgroup and the same test mount with 3,225,411,584 bytes initially
available. No swap space or external network connection was present.

| Trial | Services | Samples | Elapsed s | CPU s | Earlier CPU s | Mean memory bytes | Peak bytes | Mean tracked disk bytes | Peak tracked disk bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST, same format](hosted-current-4a08381.jsonl) | 4 | 2,318 | 75.502 | 68.783 | 0.364 | 102,673,647 | 232,894,464 | 70,723,411 | 175,738,880 |
| [REST, migration](hosted-4a08381.jsonl) | 4 | 2,758 | 92.297 | 86.625 | 0.224 | 112,064,342 | 270,512,128 | 116,943,862 | 214,331,392 |
| [Browser, same format](browser-current-4a08381.jsonl) | 3 | 1,332 | 39.706 | 23.194 | 0.281 | 49,550,538 | 158,765,056 | 15,325,787 | 66,965,504 |
| [Browser, migration](browser-upgrade-4a08381.jsonl) | 3 | 1,171 | 31.862 | 19.985 | 0.233 | 51,620,371 | 166,129,664 | 14,699,618 | 47,976,448 |

Run `python3 -B tests/performance/report.py docs/evidence/browser*-4a08381.jsonl docs/evidence/hosted*-4a08381.jsonl`.
Earlier CPU gives usage between launch and the first observations,
outside the sampled elapsed time. The longest sampling gap was 86.58 ms.
Worker high-water memory reached 195,518,464 bytes. Scratch, staging
and the catalogue journal peaked separately at 26,116,096, 19,857,408
and 61,440 bytes. Disk excludes backup storage. A new library started
with 102,400 bytes allocated. Saved data totalled 22,060,411 bytes after A, B and C
on the same-format REST path.

| REST trial | Ready s | First replacement s | Backup bytes | Backup s | Second replacement with backup s | Rollback s | Replay A / B / C s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Same format | 0.722 | 1.105 | 140,394,630 | 1.274 | 3.686 | 3.538 | 0.068 / 2.925 / 5.445 |
| Migration | 0.708 | 0.709 | 101,509,802 | 0.482 | 2.647 | 2.122 | 0.053 / 2.370 / 5.160 |

Both REST trials checked the 125,000 and 125,001 design boundary, widths,
one million cells, one busy slot, four queued jobs, 20 duplicate requests
and four revalidations. Acknowledgement took at most 7.65 ms and execution
stopped in at most 12.66 ms. The upgrade test verified 101,506,861 bytes
during migration, checked both explicit method replacements and counted
the three changed Factorial tail labels. The earlier image replayed
all three studies after restoration.

The browser journeys took 19.906 s and 17.264 s through export including
startup. They returned 23,475,922 and 23,062,910 bytes in response bodies
including replay. The combined browser and driver RSS peaks were
1,076,477,952 and 1,134,452,736 bytes outside the service. Shared pages
can count more than once. The three browser replays on each path were
exact and the provider balance remained offline.

The separate Linux contract tests in the same image covered 65 REST
operations, scoped reads, withdrawal, both regressions, 66 scale cases
and the [changed final record](../api.md#inspect-a-possible-recording-error).
Those tests had their own clients and temporary libraries. The end-to-end
browser traces above used the unmodified examples. Neither trial contacted
a hosted platform.

## Recovery with the paired solver test

The [three Ubuntu amd64 runs](runner-c98e63b.jsonl) tested `c98e63b`
and the draft test merge `be05657` with the same tree. Each disconnected
service used one CPU and a 1 GiB cap. The underlying disks had more than
80 GiB available. The rates below use the observed sampling interval
across four service lifetimes per job, excluding the test client, Docker
daemon and separate backup process.

| Job | Ready s | Assay s | Factorial fit s | Replacements s | Rollback s | Cgroup peak bytes | Sample mean bytes | CPU s / sampled s |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: |
| [Push](https://github.com/sezeryavuz/lite-compute/actions/runs/49218440902/job/151414231611) | 0.675 | 2.860 | 3.698 | 0.829, 1.830 | 1.888 | 219,643,904 | 90,458,012 | 61.107 / 65.563 |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49218443902/job/151414240301) | 0.667 | 2.606 | 3.242 | 0.824, 2.483 | 2.756 | 220,180,480 | 88,982,309 | 52.909 / 58.273 |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49218461166/job/151414295496) | 0.668 | 2.790 | 3.645 | 0.797, 1.829 | 1.904 | 221,655,040 | 90,548,009 | 59.874 / 64.271 |

Each job recorded a further 0.250 to 0.288 CPU seconds before sampling.
Worker high water reached 196,845,568 bytes. Each trial tested the design
and input limits, saturation with four waiting jobs, 20 duplicate submissions
and recovery with four revalidated jobs. The longest cancellation took
3.70 ms to acknowledge and 16.53 ms to stop. Saved data rose from 21,640,234
to 157,808,070 bytes. The 138,304,359-byte backup took at most 1.116 s.
All three replays passed in each job and final scratch, staging and
reservation usage was zero. Separate [client measurements](exchange.md#checking-the-two-amd64-clients)
show why exact replay on one host does not guarantee identical results
on another.

## Recovery after preserving shared labels

These four offline runs used `3938a6b890b09d09b1db25facd716ca29b73b6c5`
on the Linux arm64 guest. Docker built image
`a8dcacca4a5528b28261d15b8a86685065b670109d44b5d075a591db4674bbe3`
without network access. There was one CPU per service, a 1 GiB memory
limit, no swap and 3,149,816 KiB available on the ext4 volume. The
migration runs began and ended on `559e6dc`. Both workflows use
the original [Assay input](../../web/examples/assay.csv), which has
one measurement and a single unit column.

| Trial | Ready s | Replacements or update s | Rollback s | Cgroup peak bytes | Mean bytes | CPU s / sampled s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-3938a6b.jsonl) | 0.638 | 0.964, 1.876 | 2.573 | 232,558,592 | 100,784,568 | 60.503 / 68.183 |
| [REST with migration](hosted-3938a6b.jsonl) | 0.722 | 0.699, 2.417 | 2.919 | 264,417,280 | 112,015,457 | 83.009 / 90.113 |
| [Browser](browser-current-3938a6b.jsonl) | 0.947 | 0.806 | 0.779 | 159,952,896 | 51,274,095 | 17.853 / 30.661 |
| [Browser with migration](browser-upgrade-3938a6b.jsonl) | 1.055 | 1.077 | 1.229 | 166,944,768 | 51,719,427 | 21.637 / 35.413 |

Run `python3 -B tests/performance/report.py docs/evidence/hosted*-3938a6b.jsonl docs/evidence/browser*-3938a6b.jsonl`.
The 14 service lifetimes recorded 7,243 samples. Each trial used a
further 0.182 to 0.267 CPU seconds before the first samples. Across
the REST trials the worker reached 195,686,400 bytes. The object store
reached 199,651,328 bytes, staging 20,545,536, scratch 26,116,096 and
the journal 57,344. These maxima were measured separately.

Both REST trials revalidated four interrupted jobs, checked the design
boundary of 125,000 versus 125,001 records, 128 source columns, 32 design
columns, 16 matrix columns and one million cells. Twenty duplicate
submissions left one active job and four waiting. Cancellation took
at most 7.04 ms to acknowledge and 20.96 ms to stop. The same-format
backup contained 140,394,630 bytes and took 0.665 s. All three replays
matched after each restore.

From startup through export the browser took 15.007 s on the current
format and 18.079 s on the earlier one. Payloads in both directions
including replay totalled 26,816,724 and 26,457,836 bytes respectively.
The highest combined browser and driver RSS was 1,111,797,760 bytes,
measured on the client outside the service budget. Shared pages can
count twice. Both browser journeys checked zero provider usage and
replayed all three studies in a new browser after rollback.

### Checking a shared unit in the image

In 14 separate read-only containers in the guest, the `3938a6b` image
passed the following [contract scripts](../../tests/contract) at `eed86ee`.

* `unit_labels`, `transform`, `changes`, `ancestry`, `interpretation`,
  `quantities`, `version_pages` and `stages` checked conversion order,
  zero and missing values, shared labels, schema, membership and source
  hashes. The eight-record example matched its independently generated
  typed digest.
* `components`, `aggregate_grants`, `access` and `interface` checked
  admission after component removal, protected summaries, revocation
  and all 65 REST operations. Only the interface test used the separate
  schema validator.
* `exchange_check` checked all 120,007 diagnostic records and rejected
  the altered last record. `overview` found the last influential record
  and checked ties, missing Cook distances, authorization and withdrawal.

The client ran in each container alongside the service with the same
one CPU and 1 GiB total. They used a temporary filesystem for independent
libraries. Run the scripts from a [prepared checkout](../maintenance/implementation.md).
The preceding measurements use the separate ext4 volume.

## Recovery with two recorded execution environments

The guest ran `3f331f1caa0b0aee4c0157413206577b4d13d608` with Docker
image `5563ec9cba77c0f7bd4aab3eea6f4ac84a37ff6e7e66111702356dffeae59ee1`
on arm64. The service used one CPU, a 1 GiB cgroup, no swap, a 1 GiB
saved quota and an ext4 volume with 3,149,816 KiB initially available.
All requests stayed in a disconnected namespace. The migration and
rollback pair used `559e6dc` as the original build.

| Trial | Ready s | Replacements or update s | Rollback s | Cgroup peak bytes | Mean bytes | CPU s / sampled s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-3f331f1.jsonl) | 0.653 | 0.922, 1.816 | 1.903 | 234,754,048 | 103,551,912 | 61.673 / 66.833 |
| [REST with migration](hosted-3f331f1.jsonl) | 0.618 | 0.729, 2.486 | 1.959 | 272,211,968 | 112,495,149 | 81.583 / 87.065 |
| [Browser](browser-current-3f331f1.jsonl) | 0.753 | 0.749 | 0.985 | 179,810,304 | 54,139,171 | 16.920 / 29.215 |
| [Browser with migration](browser-upgrade-3f331f1.jsonl) | 0.777 | 0.834 | 0.906 | 167,534,592 | 52,848,252 | 17.965 / 29.265 |

Run `python3 -B tests/performance/report.py docs/evidence/hosted*-3f331f1.jsonl docs/evidence/browser*-3f331f1.jsonl`.
The 7,007 samples cover 14 service lifetimes. CPU time before the first
sample per service adds 0.174 to 0.245 seconds per trial. The guest
reported worker high water of 194,674,688 bytes, scratch 26,116,096,
staging 20,545,536, SQLite journal 57,344 and objects 199,651,328.
The maxima occurred at different times. The same-format backup included
140,394,630 bytes and took 0.631 seconds. The separate migration verified
101,506,861 bytes in 0.681 seconds.

Both REST trials checked a 125,000-row design and rejected 125,001,
tested 128 source columns, 32 design columns, 16 matrix columns and a
million cells, and revalidated four interrupted jobs. Twenty duplicates
left one active job and four queued. The slowest cancellation took
6.76 ms to acknowledge and 19.43 ms to stop. Both trials reproduced
all three studies after recovery.

The current browser checked the pending library selection before
recomputation and verified the reported targets afterwards. It reached
export for all three studies in 13.655 s including startup. New and
restored clients together received 23,435,692 response bytes and sent
23,250,515 request bytes. The client on the earlier version took 14.764 s.
Its corresponding totals were 23,049,568 and 3,370,672 bytes. Current
replay uploads the reference diagnostic records. These are body sizes,
excluding protocol overhead. No provider calls were charged. Both
restored browser sessions obtained three exact matches with no reported
errors. Peak client RSS including the driver was 1,103,593,472 bytes
outside the service budget. Shared pages may count more than once.

Separate read-only containers ran the [offline contracts](../../tests/contract)
in the same image with their client sharing the 1 GiB service budget.
`runtime_identity`, `interface`, `exchange_check`, `unit_labels`, `replay`,
`stages`, `private_replay`, `access`, `aggregate_grants`, `components`, `canary`,
`overview`, `changes`, `transform`, `damage`, `receipt_checks` and `consumer`
passed. The [Mac transfer](exchange.md#a-separate-digest-for-each-execution)
used a separate client and the same revision on both systems.

### Verify the browser observations

Run `python3 -IB tests/maintenance/evidence.py` from a checkout.
The [browser record check](../../tests/performance/browser_records.py)
verifies the phase order, finished reports, application timings, all
population counts and both sets of hashes. It compares response body
sizes with the three full exports. In the current trial the three input
files total 1,644,213 bytes. The REST measurement records 19,855,900
additional bytes of diagnostics. The replay request bodies must cover
at least their sum. The earlier client did not stage these files.
Twenty-two in-memory alterations check that missing or inconsistent
evidence fails, including a byte count one below that minimum.

These checks detect inconsistent summaries. Preserve the complete study
and both environment records separately for scientific review.

## Repeating the disconnected upgrade at 931f417

The offline image for `931f417ffe70b438afb5fe7d21b88224e74342bf` was
`158d8ced2bd1a8de87294818b0c7503872d196fe3cf3ac544fd65b247085caf5`.
The Linux arm64 guest ran four isolated drills with no external route,
one CPU, 1 GiB for the service including its helpers, no swap and a
separate 1 GiB saved-data quota. The ext4 study volume started with
3,149,816 KiB available. Upgrade and restore used `559e6dc` as the
earlier build. These observations describe the local guest.

| Trial | Ready s | Replacements or update s | Rollback s | Cgroup peak bytes | Mean bytes | CPU s / sampled s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-931f417.jsonl) | 0.890 | 1.102, 2.868 | 2.037 | 233,799,680 | 102,103,684 | 65.921 / 72.567 |
| [REST with migration](hosted-931f417.jsonl) | 0.657 | 0.701, 3.274 | 2.161 | 269,586,432 | 111,866,795 | 83.930 / 89.979 |
| [Browser](browser-current-931f417.jsonl) | 0.825 | 0.808 | 0.900 | 178,921,472 | 56,071,233 | 17.816 / 30.189 |
| [Browser with migration](browser-upgrade-931f417.jsonl) | 0.783 | 1.239 | 1.344 | 168,206,336 | 52,409,016 | 20.253 / 33.871 |

Recompute these summaries from the checkout with
`python3 -B tests/performance/report.py docs/evidence/hosted*-931f417.jsonl docs/evidence/browser*-931f417.jsonl`.
There were 7,301 samples over 14 service lifetimes, with 0.183 to
0.283 additional CPU seconds before sampling in each drill. The highest
worker reading was 196,169,728 bytes. Objects peaked at 199,651,328,
staging at 19,857,408, worker scratch at 26,116,096 and the journal
at 61,440. These maxima need not coincide. A same-format backup covered
140,394,630 bytes in 1.160 s. In the upgrade trial a backup covered
101,509,802 bytes in 0.898 s. The migration verified 101,506,861 bytes
in 0.759 s.

Both REST drills accepted 125,000 design rows and rejected 125,001,
exercised width and cell limits, retried the same request 20 times,
reached one running job and four waiting jobs and checked four interrupted
jobs. The slowest cancellation took 7.14 ms to acknowledge and 11.88 ms
to stop. Both recovered all three calculations.

The two browser drills reached export in 14.663 s and 16.222 s including
startup. In the current drill the two sessions together sent 23,450,468
bytes and received 23,250,515. In the upgrade drill those totals were
23,073,812 and 3,370,672. These count HTTP bodies on the isolated network.
Client and driver RSS peaked at 1,134,563,328 bytes outside the service
cgroup and may count shared pages twice. Each restored browser checked
all three studies with no reported error. Run
`python3 -IB tests/maintenance/evidence.py` to verify consistency and
check deliberately altered copies in memory.

## Disconnected recovery at aa1fcf7

We repeated the four drills after tightening sampling key checks. The tested revision was
`aa1fcf72f525afe1bfa671bedf2982d4d2393dcb` and the Linux arm64 image was
`ef6fb411cfbf051dbadcebf6c2ec8549514a3edb594d294eae69ef908db25d70`.
The guest had no external route and no swap. The service ran with
one CPU, 1 GiB including helpers and a separate 1 GiB saved-data limit.
The ext4 volume started with 3,149,816 KiB available. The two upgrade
trials began and ended on `559e6dc`.

| Trial | Ready s | Replacements or update s | Rollback s | Cgroup peak bytes | Mean bytes | CPU s / sampled s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-aa1fcf7.jsonl) | 0.773 | 0.959, 3.430 | 3.228 | 229,605,376 | 102,840,900 | 73.322 / 80.201 |
| [REST with migration](hosted-aa1fcf7.jsonl) | 0.788 | 0.892, 3.260 | 2.603 | 269,987,840 | 112,331,916 | 90.066 / 96.820 |
| [Browser](browser-current-aa1fcf7.jsonl) | 0.926 | 0.869 | 0.876 | 181,002,240 | 53,790,764 | 18.694 / 33.168 |
| [Browser with migration](browser-upgrade-aa1fcf7.jsonl) | 0.873 | 0.784 | 0.868 | 167,129,088 | 51,675,861 | 18.447 / 29.875 |

There were 7,558 samples over 14 service lifetimes. Recompute with
`python3 -B tests/performance/report.py docs/evidence/hosted*-aa1fcf7.jsonl docs/evidence/browser*-aa1fcf7.jsonl`.
The worker peaked at 194,019,328 bytes. The separate maxima for
objects, staging, worker scratch and the journal were 199,651,328,
19,857,408, 26,116,096 and 69,632 bytes.

The same-format backup covered 140,394,630 bytes in 1.246 s.
The upgrade backup covered 101,509,802 bytes in 0.692 s and
the migration verified 101,506,861 bytes in 0.851 s. Both REST
runs exercised the 125,000 and 125,001 row boundary, width and cell
limits, 20 duplicate submissions, one running job, four queued jobs and
four interruptions. Cancellation took at most 8.23 ms to acknowledge
and 12.27 ms to stop. All three studies recovered in each trial.

| Browser trial including restore | Initial export s | Requests | HTTP bodies sent / received, bytes | Peak client RSS bytes |
| --- | ---: | ---: | ---: | ---: |
| Same format | 17.696 | 316 | 23,455,730 / 23,250,851 | 1,093,996,544 |
| Migration | 15.802 | 313 | 23,047,149 / 3,370,672 | 1,115,901,952 |

The client ran outside the service cgroup. Its RSS includes the browser
and driver, so it can count shared pages more than once. Body counts
describe local connections. No live deployment took place.

## Disconnected recovery at a78ea4f

These drills checked recovery with session credential protection present. The tested revision was
`a78ea4f0f4f61e7789539855a7dbc9b34604e952` and the Linux arm64 image was
`48677c6ade28fada9fc614f05ec05a0b8c1ea28a2bd1264f3196466b61ce1271`.
The guest had no external route and no swap. The service ran with
one CPU, 1 GiB including helpers and a separate 1 GiB saved-data limit.
The ext4 volume started with 3,149,816 KiB available. The two upgrade
trials began and ended on `559e6dc`.

| Trial | Ready s | Replacements or update s | Rollback s | Cgroup peak bytes | Mean bytes | CPU s / sampled s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-a78ea4f.jsonl) | 0.649 | 0.990, 2.496 | 2.096 | 233,185,280 | 104,087,857 | 67.614 / 73.311 |
| [REST with migration](hosted-a78ea4f.jsonl) | 0.721 | 0.874, 2.854 | 1.974 | 269,512,704 | 110,841,375 | 81.394 / 87.395 |
| [Browser](browser-current-a78ea4f.jsonl) | 0.774 | 0.775 | 0.811 | 179,130,368 | 56,166,242 | 16.837 / 28.818 |
| [Browser with migration](browser-upgrade-a78ea4f.jsonl) | 0.778 | 1.452 | 1.056 | 167,931,904 | 53,935,911 | 18.292 / 29.595 |

There were 7,161 samples over 14 service lifetimes. Recompute with
`python3 -B tests/performance/report.py docs/evidence/hosted*-a78ea4f.jsonl docs/evidence/browser*-a78ea4f.jsonl`.
The worker peaked at 196,161,536 bytes. The separate maxima for
objects, staging, worker scratch and the journal were 199,651,328,
20,545,536, 26,116,096 and 57,344 bytes.

The same-format backup covered 140,394,630 bytes in 0.997 s.
The upgrade backup covered 101,509,802 bytes in 0.517 s and
the migration verified 101,506,861 bytes in 0.705 s. Both REST
runs exercised the 125,000 and 125,001 row boundary, width and cell
limits, 20 duplicate submissions, one running job, four queued jobs and
four interruptions. Cancellation took at most 8.32 ms to acknowledge
and 13.78 ms to stop. All three studies recovered in each trial.

| Browser trial including restore | Initial export s | Requests | HTTP bodies sent / received, bytes | Peak client RSS bytes |
| --- | ---: | ---: | ---: | ---: |
| Same format | 13.522 | 305 | 23,447,825 / 23,250,851 | 1,087,795,200 |
| Migration | 13.895 | 312 | 23,062,845 / 3,370,672 | 1,099,489,280 |

The client ran outside the service cgroup. Its RSS includes the browser
and driver, so it can count shared pages more than once. Body counts
describe local connections. No live deployment took place.

## Disconnected recovery at 4ed61ad

These four drills exercised storage reservations across service interruptions. The tested revision was
`4ed61ad5263a3195b523cc37fdd3ea790197e23b` and the Linux arm64 image was
`b2ae9ff51f409d9e8f4541e37a869fb70a22a43b78330e068b4963a5e0ade4a6`.
The guest had no external route and no swap. The service ran with
one CPU, 1 GiB including helpers and a separate 1 GiB saved-data limit.
The ext4 volume started with 3,149,816 KiB available. The two upgrade
trials began and ended on `559e6dc`.

| Trial | Ready s | Replacements or update s | Rollback s | Cgroup peak bytes | Mean bytes | CPU s / sampled s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-4ed61ad.jsonl) | 0.695 | 1.031, 2.179 | 2.137 | 233,914,368 | 102,179,754 | 64.476 / 70.384 |
| [REST with migration](hosted-4ed61ad.jsonl) | 0.727 | 0.931, 2.879 | 2.145 | 267,739,136 | 110,289,025 | 83.872 / 89.952 |
| [Browser](browser-current-4ed61ad.jsonl) | 0.849 | 0.817 | 0.860 | 181,596,160 | 57,452,694 | 17.317 / 29.455 |
| [Browser with migration](browser-upgrade-4ed61ad.jsonl) | 0.936 | 0.914 | 0.994 | 166,240,256 | 52,594,736 | 19.537 / 31.617 |

There were 7,187 samples over 14 service lifetimes. Recompute with
`python3 -B tests/performance/report.py docs/evidence/hosted*-4ed61ad.jsonl docs/evidence/browser*-4ed61ad.jsonl`.
The worker peaked at 194,527,232 bytes. The separate maxima for
objects, staging, worker scratch and the journal were 199,651,328,
19,857,408, 26,116,096 and 61,440 bytes.

The same-format backup covered 140,394,630 bytes in 0.738 s.
The upgrade backup covered 101,509,802 bytes in 0.625 s and
the migration verified 101,506,861 bytes in 0.708 s. Both REST
runs exercised the 125,000 and 125,001 row boundary, width and cell
limits, 20 duplicate submissions, one running job, four queued jobs and
four interruptions. Cancellation took at most 11.57 ms to acknowledge
and 14.39 ms to stop. All three studies recovered in each trial.

| Browser trial including restore | Initial export s | Requests | HTTP bodies sent / received, bytes | Peak client RSS bytes |
| --- | ---: | ---: | ---: | ---: |
| Same format | 13.902 | 310 | 23,456,461 / 23,250,851 | 1,089,286,144 |
| Migration | 14.635 | 319 | 23,077,224 / 3,370,672 | 1,094,746,112 |

The client ran outside the service cgroup. Its RSS includes the browser
and driver, so it can count shared pages more than once. Body counts
describe local connections. No live deployment took place.

## Disconnected recovery at aa13a37

These four trials used the [new recovery checks](reserve.md). The tested revision was
`aa13a37d026b92c17c2576fd210b69cc505f54d1` and the Linux arm64 image was
`0440bba5b02a268b3474a8c08be4be98f193cf692fd231dcb31e0237ab3c7419`.
The guest had no external route and no swap. The service ran with
one CPU, 1 GiB including helpers and a separate 1 GiB saved-data limit.
The ext4 volume started with 3,149,816 KiB available. The two upgrade
trials began and ended on `559e6dc`.

| Trial | Ready s | Replacements or update s | Rollback s | Cgroup peak bytes | Mean bytes | CPU s / sampled s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-aa13a37.jsonl) | 0.670 | 0.906, 1.890 | 1.936 | 233,086,976 | 102,539,139 | 62.535 / 68.011 |
| [REST with migration](hosted-aa13a37.jsonl) | 0.624 | 0.716, 2.653 | 2.186 | 275,578,880 | 114,855,249 | 82.937 / 88.706 |
| [Browser](browser-current-aa13a37.jsonl) | 0.847 | 0.682 | 0.989 | 179,744,768 | 54,771,708 | 17.220 / 29.266 |
| [Browser with migration](browser-upgrade-aa13a37.jsonl) | 0.923 | 0.809 | 0.979 | 167,997,440 | 53,653,447 | 17.948 / 29.101 |

There were 7,026 samples over 14 service lifetimes. Recompute with
`python3 -B tests/performance/report.py docs/evidence/hosted*-aa13a37.jsonl docs/evidence/browser*-aa13a37.jsonl`.
The worker peaked at 194,772,992 bytes. The separate maxima for
objects, staging, worker scratch and the journal were 199,651,328,
19,857,408, 26,116,096 and 57,344 bytes.

The same-format backup covered 140,394,630 bytes in 0.663 s.
The upgrade backup covered 101,509,802 bytes in 0.575 s and
the migration verified 101,506,861 bytes in 0.698 s. Both REST
runs exercised the 125,000 and 125,001 row boundary, width and cell
limits, 20 duplicate submissions, one running job, four queued jobs and
four interruptions. Cancellation took at most 8.03 ms to acknowledge
and 10.72 ms to stop. All three studies recovered in each trial.

| Browser trial including restore | Initial export s | Requests | HTTP bodies sent / received, bytes | Peak client RSS bytes |
| --- | ---: | ---: | ---: | ---: |
| Same format | 14.099 | 309 | 23,455,806 / 23,250,851 | 1,089,892,352 |
| Migration | 14.098 | 311 | 23,059,007 / 3,370,672 | 1,099,935,744 |

The client ran outside the service cgroup. Its RSS includes the browser
and driver, so it can count shared pages more than once. Body counts
describe local connections. No live deployment took place.

## Replacing a build without changing the study recipes

Revision `6b939a1c30a74189d03590ba34ca4bcf08934467` ran in a Linux
arm64 guest with no external interface, no swap, three virtual CPUs and
4 GiB of memory. Docker 29.10.2 built the two local images without a
network device using the pinned inputs. Each service ran read-only
with one CPU, 1 GiB for the whole service group, a 1 GiB saved-data
limit and 72 tasks. The first empty ext4 disk had 3,133,032 KiB free.
It failed the 3 GiB precondition and was replaced before creating a
library. The new volume had 3,147,460 KiB available after setup.

| Source | Local Docker image ID |
| --- | --- |
| `ba396c77571297cdbe33b1dfb0bee87b22c7e379` | `a922240c189918dbb6253525000effb879b4d21ff6840041eef2a9f8d0e0212c` |
| `6b939a1c30a74189d03590ba34ca4bcf08934467` | `f448e330f0d6f58ec1b5ff4b06a1e333352027609a79a8137451a2bdf0e00311` |

### What survived the change

The first and last service in each paired trial ran `ba396c7`. The
intermediate service ran `6b939a1`. Both use storage format 2. The
format check correctly performed no migration. The [format 1
upgrade](#disconnected-recovery-at-aa13a37) is a separate check.

After the update, all three saved answers retained the same estimates,
counts and input versions. Of 27 result digests, Motion retained 27,
Assay 24 and Factorial 25. Motion identified an environment change only.
Assay reported reader, transformation and method changes. Factorial
reported reader and method changes. The environment also changed in
both cases. Repeating each fresh result gave an exact match. The
[native check](../../tests/contract/implementation_upgrade.py) on
Apple silicon found the same differences, in the same order.

A second [recovery case](../../tests/contract/level_restore_upgrade.py)
on Apple silicon tested the [numeric zero correction](../methods/population.md#which-zero-counts).
The earlier Wilson result counted two events among four. Both the
original and its paired snapshot kept that record for inspection.
The updated library counted four. Each restore denied an earlier
client credential, honored the later withdrawal and preserved a
later simulated provider pause. Use the corrected build to review
the restored historical records. The old binary predates the warning.

### Four local measurements

All times below are seconds. The first replacement follows an interrupted
process. The second includes the stop and backup. The browser update
column measures readiness after the backup. Browser times cover the
two separate interactions with the original and restored libraries.

| Report | Ready | First replacement | Second replacement or browser update | Rollback | Peak service bytes | Browser study / replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Service](hosted-current-6b939a1.jsonl) | 0.659 | 0.968 | 2.047 | 1.984 | 228,634,624 | — |
| [Service with update](hosted-6b939a1.jsonl) | 0.673 | 0.853 | 2.054 | 2.167 | 249,729,024 | — |
| [Browser](browser-current-6b939a1.jsonl) | 0.979 | — | 0.717 | 0.875 | 178,216,960 | 13.600 / 12.052 |
| [Browser with update](browser-upgrade-6b939a1.jsonl) | 0.830 | — | 0.807 | 0.935 | 181,383,168 | 12.699 / 13.099 |

Across 14 service lifetimes and 7,042 observations the sampled windows
covered 216.062 s. The service used 179.244 CPU seconds, including
workers. Its duration-weighted mean cgroup reading was 89,764,670 bytes.
Peak worker RSS was 194,588,672 bytes. Scratch reached 26,116,096 bytes,
and stored objects 179,924,992 bytes. The separate client used Chromium
and ChromeDriver 159.0.8154.58. Its peak browser process tree including
the driver was 1,077,547,008 bytes, outside the service group.

The service-only trial reached the 125,000-row design boundary and
refused the next row. It also checked width, cells and vectors. A
saturated queue had one active and four waiting requests. Twenty
retries shared an operation. Cancellation took 6.46 ms to acknowledge
and 10.28 ms to stop. Both service trials revalidated the four
interrupted waiting requests. The backups occupied 140,398,726 and
101,677,068 bytes. See the [separate full-capacity
exercise](performance.md) for the 1 GiB backup.

### Reproduce the paired test

Build the two reviewed images from their respective commits.
Use the [dedicated VM setup](#repeat-in-a-disposable-vm) and the
test harness at `1739810`. The optional setting below requires two
different builds with the same supported recipes and schema. Leave
it unset for the older format 1 test. No provider is connected.

```sh
export LC_DISPOSABLE_STORAGE=/study/lite-compute-dev
export LC_PRIOR_IMAGE=lite-compute-dev:ba396c7 LC_PRIOR_METHODS=current
LC_HOSTED_FULL=1 python3 -B tests/performance/hosted.py lite-compute-dev:6b939a1
LC_ISOLATED_VM=1 python3 -B tests/performance/browser_host.py lite-compute-dev:6b939a1
unset LC_PRIOR_IMAGE LC_PRIOR_METHODS
```

For the single-build runs use the same two commands without either prior
setting. The recorded single-build trials used the harness at `6b939a1`.
For the native checks, set `old` and `new` to the complete executables
from the first and second rows above. Verify them using the
[development environment](../maintenance/implementation.md).

```sh
python3 -B tests/contract/implementation_upgrade.py "$old" "$new"
python3 -B tests/contract/level_restore_upgrade.py "$old" "$new"
python3 -IB tests/maintenance/evidence.py
python3 -B tests/performance/report.py docs/evidence/hosted*-6b939a1.jsonl docs/evidence/browser*-6b939a1.jsonl
```

The offline audit checks the image order, boundaries, exact differences,
timings and retained format. It rejects 15 altered reports from this pair,
including a false migration and a changed first difference. In the
36 browser trials it also rejects 181 alterations, including a retained
format with the wrong type or a spurious migration field. Keys are
sorted and only unset replay states on initial visits are omitted.
All measurements are local. The operator and the service still require
independent review before any deployment.

## Interrupt a running import

The [first failed check](https://github.com/sezeryavuz/lite-compute/actions/runs/49269642878/job/151584283514)
at `57c1430` expected one running and one queued draft. The fixture
omitted the measurement unit. A validation could stop with `UNIT`
before processing a single row. The next job could then start before
the test stopped the service. That check did not capture the state at
shutdown, so its exact sequence is unknown.

A controlled reproduction used the same revision on macOS arm64.
For a column of 290,000 integers the incomplete declaration failed in
0.212 s. Stopping after that refusal left one running and zero queued
at recovery. With the explicit dimensionless unit `1` the same file
validated in 1.590 s. These are single observations.

At `922f052`, [validation](../../tests/contract/validation.py) keeps
the missing unit as a negative case. It waits for normalized rows
before the cancellation, revocation and shutdown tests. A read-only
transaction verifies the durable state of the disposable catalogue
while the test stops its own service. This keeps the state stable until
the crash. The test checks the recovery counters, the absence of a
partial table, completion of the seven-row queued review, release
of reservations and a fresh review of all 290,000 original rows.
[Component removal](../../tests/contract/components.py) also checks a
queued analysis. The restart disables columnar processing and statistics,
keeps earlier results inspectable and starts no worker for that queue.

Six repetitions of each check passed with executable `a1b68fc` on
macOS arm64. From the checkout containing the revised tests, set
`APP` to the path of a verified full build and run

```sh
python3 -B tests/contract/validation.py "$APP"
python3 -B tests/contract/components.py "$APP"
```

Each check creates its own library and chooses a free loopback port.
Never interrupt a working installation to reproduce these tests.

## Restoring the same amd64 installation

The [records](dispatch-4d0ffe1.jsonl) at `4d0ffe1` cover three one-CPU
Linux amd64 trials with networking disabled and a 1 GiB service limit.
Each [GitHub job](exchange.md#solver-reports-from-the-restored-containers)
built the image twice, including one rebuild with networking disabled
for every build step. Within each pair the executable and installed
inventory matched across 2,225 entries and 302,558,620 bytes.
The six image identifiers differed. The compressed image exports ranged from 100,303,188 to 100,313,915 bytes.

| Job | Samples | Measured s | CPU s | Mean bytes | Peak bytes | Worker high water, bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Push | 2,188 | 68.311 | 62.429 | 89,543,697 | 221,372,416 | 198,111,232 |
| Draft update | 2,606 | 88.237 | 81.077 | 90,141,431 | 220,073,984 | 195,608,576 |
| Draft edit | 2,577 | 87.405 | 81.452 | 91,290,884 | 222,220,288 | 198,189,056 |

Means weight four service lifetimes by their sampled duration. Peaks
are cgroup peaks including workers. The worker high water is separate
and can include shared pages. CPU before sampling added 0.305 to 0.382 s.
These timings exclude the client and the backup and migration tools.

| Job | Initial ready s | Replacement one s | Backup s | Backup bytes | Replacement two s | Rollback s | A / B / C replay s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Push | 0.756 | 0.937 | 1.263 | 138,304,359 | 2.765 | 2.783 | 0.063 / 2.571 / 4.810 |
| Draft update | 0.925 | 1.069 | 1.445 | 138,304,359 | 3.214 | 3.280 | 0.075 / 3.400 / 6.118 |
| Draft edit | 0.879 | 1.067 | 0.737 | 138,304,519 | 2.436 | 2.550 | 0.078 / 3.267 / 6.085 |

The first interval covers interruption through readiness. The second
includes a stopped backup and refusal of the wrong library identity.
The rollback interval includes saving the current restrictions, refusal
of the incompatible catalogue, restore and startup. Each exercise verified
four recovered jobs, two readbacks and all three fresh replays.
The first studies saved 21,640,234 bytes. All jobs passed the capacity
and width checks, including 20 duplicate submissions and a full queue.
Cancellation took at most 50.3 ms to acknowledge and 65.13 ms to stop.
Scratch, staging and outstanding reservations returned to zero.
See the [separate cross-machine comparison](exchange.md#solver-reports-from-the-restored-containers)
before using any digest as a reference.

## Repeating the amd64 recovery after the browser job split

The [three captures](dispatch-18bbfb5.jsonl) at `18bbfb5` follow the
[previous procedure](#restoring-the-same-amd64-installation) with one
CPU, a 1 GiB service ceiling and no container network. Within each
job both images contained the same executable and installed files,
2,225 entries totaling 302,603,676 bytes. There were six different
image IDs. Compressed image exports ranged from 100,318,831 to
100,336,516 bytes.

| Job | Samples | Measured s | CPU s | Mean bytes | Peak bytes | Worker high water, bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Push](https://github.com/sezeryavuz/lite-compute/actions/runs/49299294005/job/151687000084) | 2,086 | 63.839 | 59.510 | 90,078,496 | 219,004,928 | 195,014,656 |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49299306012/job/151687042990) | 2,065 | 62.826 | 58.522 | 89,957,707 | 220,778,496 | 196,853,760 |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49299318245/job/151687086454) | 2,573 | 86.851 | 79.932 | 89,951,545 | 220,561,408 | 197,562,368 |

| Job | Initial ready s | Replacement one s | Backup s | Backup bytes | Replacement two s | Rollback s | A / B / C replay s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Push | 0.653 | 0.803 | 0.544 | 138,304,359 | 1.806 | 1.870 | 0.043 / 2.448 / 4.390 |
| Draft update | 0.653 | 0.776 | 0.529 | 138,304,359 | 1.746 | 1.817 | 0.044 / 2.393 / 4.376 |
| Draft edit | 0.916 | 1.086 | 1.266 | 138,304,359 | 2.986 | 3.108 | 0.074 / 3.347 / 6.000 |

The mean weights four disjoint service lifetimes per job by elapsed
sampling time. Peaks include workers. Startup before sampling consumed
another 0.233–0.341 CPU s per job. Only the replacement and rollback
intervals include downtime. The service resource figures exclude the
client and the separate backup and migration commands.

Twenty duplicate submissions took a single slot. Four waiting jobs
filled the queue. Cancellation took at most 38.86 ms to acknowledge
and 43.01 ms to stop. On each interruption the active job failed without
a partial run. The four waiting jobs completed after restart. The checks
also covered two readbacks of A–C and the fresh replays. The
[solver comparison](exchange.md#when-all-three-target-reports-agree)
limits the conclusions one can draw about another machine.

## Recovery on the two observed amd64 targets

The [three records](dispatch-f89b778.jsonl) at `f89b778` cover
the [same recovery checks](#restoring-the-same-amd64-installation)
on standard Linux hosts. The service had one CPU, a 1 GiB ceiling
and no external network. Each primary build and its offline rebuild
had the same executable and file inventory, with 2,225 entries and
302,698,636 installed bytes. The six image IDs were distinct.
Compressed exports ranged from 100,350,919 to 100,361,733 bytes.

| Job | Samples | Measured s | CPU s | Mean bytes | Peak bytes | Worker high water, bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Push](https://github.com/sezeryavuz/lite-compute/actions/runs/49325525688/job/151780189689) | 2,167 | 67.824 | 61.962 | 89,724,387 | 220,012,544 | 195,887,104 |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49325532551/job/151780211687) | 2,248 | 70.746 | 62.155 | 88,897,591 | 220,573,696 | 196,784,128 |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49325635085/job/151780574843) | 2,580 | 87.510 | 81.585 | 91,351,600 | 221,032,448 | 197,066,752 |

| Job | Initial ready s | Replacement one s | Backup s | Backup bytes | Replacement two s | Rollback s | A / B / C replay s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Push | 0.716 | 0.896 | 1.448 | 138,304,359 | 2.851 | 2.638 | 0.063 / 2.810 / 4.569 |
| Draft update | 0.862 | 0.948 | 1.694 | 138,304,359 | 3.245 | 3.198 | 0.468 / 2.502 / 4.772 |
| Draft edit | 0.888 | 1.067 | 0.735 | 138,304,519 | 2.437 | 2.466 | 0.074 / 3.240 / 6.067 |

The mean weights the four instrumented service lifetimes per job
by their duration. Peak includes workers. Another 0.298–0.370 CPU s
elapsed before sampling. The totals exclude the client and separate
backup and migration processes. Each job confirmed the single active
slot, 20 duplicate requests and four waiting jobs. Cancellation took
at most 4.99 ms to acknowledge and 18.88 ms to stop. After interruption,
all four queued jobs completed and the interrupted work left no partial
answer. Recovery and rollback preserved the A–C results for that job.

See the [solver comparison](exchange.md#different-targets-in-two-draft-jobs)
for the differing Factorial digest. These container jobs passed.
Each workflow failed its browser and aggregate checks on the same
revision. The browser test imported a reference calculator with the
same filename as a test helper. The [dispatcher test](../../tests/maintenance/suites.py)
now also checks for this ambiguity.

## Recovery with the same study recipes and new implementation digests

We repeated the [paired exercise](#reproduce-the-paired-test)
using `6cd644f` alone, then upgrading from `18bbfb5` to `6cd644f`
and restoring the older snapshot with the older build. The same
[offline guest](rebuild.md#verifying-the-installed-tree-and-calculation-in-a-disconnected-guest)
provided one CPU and 1 GiB per service. An ext4 test volume started
with 3,281,964 KiB available. No external network or swap was present.
The operator must still check the installation and mount on a real
target.

| Build | Docker image ID |
| --- | --- |
| `18bbfb5` | `d1a1e6f26e7121651c6a8c6e3ebdba2c7e5f412b072f52dd637b15f7ec8085c0` |
| `6cd644f` | `7ad12ca910a6d060cb85b809470064d07ffd594e4a6730b1fc69634528da5bd7` |

Times are seconds. Service peak includes workers. The first replacement
follows interruption. The second REST replacement includes downtime and
backup. Browser update measures readiness after backup. The last column
times the scripted visits before backup and after rollback separately.

| Test | Ready | First replacement | Second replacement or browser update | Rollback | Peak service bytes | Browser study / replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-6cd644f.jsonl) | 0.625 | 0.922 | 2.004 | 2.091 | 232,038,400 | — |
| [REST upgrade](hosted-6cd644f.jsonl) | 0.673 | 0.759 | 2.190 | 2.113 | 247,304,192 | — |
| [Chromium](browser-current-6cd644f.jsonl) | 1.027 | — | 0.884 | 0.802 | 179,736,576 | 15.053 / 12.074 |
| [Chromium upgrade](browser-upgrade-6cd644f.jsonl) | 1.197 | — | 0.864 | 0.935 | 180,670,464 | 13.087 / 12.182 |

Across 14 service lifetimes and 7,018 readings, the sampled windows
totaled 214.293 s and 175.996 CPU s. The duration-weighted mean charge
was about 88.6 MB. Worker RSS peaked at 197,124,096 bytes. Scratch
reached 26,116,096 bytes, staging 19,857,408 bytes and the catalogue
journal 57,344 bytes. The separate Chromium and ChromeDriver client
used version 159.0.8154.58. Browser tree RSS peaked at 1,082,564,608
bytes, **outside the service budget**. The first browser observation
counted 22,628,037 response body bytes and 1,648,261 request body bytes,
excluding protocol overhead.

In both REST trials, 20 retries shared one slot. The four waiting
jobs were revalidated on restart. The slowest cancellation took
7.98 ms for acknowledgment and 11.17 ms to stop. Tests included
125,000 versus 125,001 design rows, the million-cell and width limits,
refusal of a newer catalogue format and retention of withdrawals. The backups
measured 140,398,726 bytes in 0.779 s for the single build and
101,677,068 bytes in 0.555 s for the upgrade. The upgrade exercised
the large boundaries after replacement. Backup sizes therefore refer
to different library contents.

No catalogue format change was needed. On the upgraded service,
Motion retained all 27 computation checks and reported an environment
change. Assay retained 24. Its parser, transformation and method
implementations changed. Factorial retained 25, with changes to the
parser and method. Repeating each calculation on the new build gave
an exact match. Restoring the original build and data also gave exact
matches to the original A, B and C results. Each browser visit confirmed
the same counts and numerical hashes as the corresponding REST test.
Both statistical receipts reported NeoverseN1 twice. The Factorial
solver difference had bits `3c52ae2b782ae29a`.

Run `python3 -IB tests/maintenance/evidence.py` to check these
measurements, their file digests and the numerical comparison with
the [timed series](performance.md#six-studies-in-a-disconnected-arm64-container).
The browser files omit an empty verification state on a first run.
They retain all replay states. These local tests did not deploy a service.

### Seventeen additional checks on the timed build

The [first image from the offline build](rebuild.md#verifying-the-installed-tree-and-calculation-in-a-disconnected-guest)
at `d0c93c5` passed all 17 scripts below. Each ran inside a fresh,
read-only Linux arm64 container with networking disabled, one CPU,
1 GiB of RAM, no Linux capabilities and a disposable temporary
filesystem. The API checks used the separately verified test validator.
Docker warned about swap controls on each invocation. We confirmed
that the guest had no swap devices. These runs do not establish the
effectiveness of an external swap control.

| Area | Scripts in `tests/contract` |
| --- | --- |
| Numbers and table boundaries | `numeric_levels`, `selection_bounds`, `interpretation`, `text_bounds` |
| Storage | `recovery`, `pressure`, `reduced_limits`, `retention_policy`, `damage`, `upload_crash` |
| Simulated access | `provider_settings`, `provider_access`, `provider_quarantine`, `canary` |
| Independent client | `interface`, `stages`, `exchange_check` |

The client checked all 66 successful REST operations, the first
change in each of three implementation layers and a final-row edit
among 120,007 diagnostic records. The [two-way verification](exchange.md#replaying-the-timed-builds-in-both-directions)
uses the same executable with independent exports.

## Recovery on three SkylakeX jobs

Three Linux amd64 jobs ran the [same disconnected rehearsal](#recovery-on-the-two-observed-amd64-targets)
with the tree at `723be15e57fd389b60b3c48611126fa7567ba9ed`. The
two draft jobs built merge `e1c8ed0f605545cabaaa31da79e42298a39184bf`
with that same tree. All six installed trees had 2,225 entries and
302,735,500 regular file bytes. Each initial build matched its own
offline rebuild. The two draft executables matched each other. The push
build carries the branch revision. Compressed exports varied between
100,364,220 and 100,368,153 bytes.

| Job | Samples | Measured s | CPU s | Mean bytes | Peak bytes | Worker high water, bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Push](https://github.com/sezeryavuz/lite-compute/actions/runs/49339860978/job/151831806125) | 2,080 | 63.498 | 59.219 | 90,127,954 | 219,701,248 | 196,239,360 |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49339865937/job/151831824505) | 2,506 | 83.602 | 76.783 | 90,163,206 | 220,741,632 | 196,071,424 |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49339940567/job/151832096623) | 2,195 | 68.707 | 62.662 | 89,551,478 | 219,590,656 | 196,653,056 |

| Job | Initial ready s | Replacement one s | Backup s | Backup bytes | Replacement two s | Rollback s | A / B / C replay s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Push | 0.642 | 0.804 | 0.559 | 138,304,359 | 1.801 | 1.864 | 0.045 / 2.418 / 4.387 |
| Draft update | 0.838 | 0.993 | 1.292 | 138,304,359 | 2.893 | 2.991 | 0.086 / 3.213 / 5.775 |
| Draft edit | 0.777 | 0.919 | 1.612 | 138,304,359 | 3.071 | 2.940 | 0.056 / 2.602 / 4.749 |

The measurements include the worker with the coordinator and exclude
the separate test client. Samples cover four service lifetimes. CPU time
before sampling was 0.239, 0.315 and 0.287 seconds respectively. Each
queue reached one active and four waiting jobs. Twenty duplicate
submissions in each job shared an operation. The slowest cancellation
acknowledgement took 5.69 ms, with execution stopped in 19.32 ms.
All three runs refused the incompatible catalogue and retained the
withdrawal across rollback.

Verify the [three observations](dispatch-723be15.jsonl) using
`python3 -IB tests/maintenance/dispatch_observations.py` at `bcdccb6`.
The [solver comparison](exchange.md#one-target-across-three-more-runners)
is separate from the browser and overall workflow results.

## Ninety-seven contracts without external networking

The [first offline arm64 image](rebuild.md#two-further-offline-builds-on-linux-arm64)
at `723be15e57fd389b60b3c48611126fa7567ba9ed` ran the three
non-browser groups of the [test dispatcher](../../tests/maintenance/studies.sh)
in order. Each script had a fresh read-only container, one CPU and
1 GiB for the application **and** test client. They shared no writable
library or test directory. The Linux guest had no network interface
except loopback and no route. It had no swap devices. Docker warned
on every launch that separate swap control was unavailable.

| Group | Passed | Failed | Skipped | Elapsed seconds |
| --- | ---: | ---: | ---: | ---: |
| REST and scientific studies | 63 | 0 | 0 | 880 |
| Estimators | 23 | 0 | 0 | 1,149 |
| Distributions | 11 | 0 | 0 | 620 |

The full exercise took 2,649 s including container launches, measured
by recording whole wall-clock seconds at each start and finish.
These times describe the test suite. For application latency see
[the measured workloads](performance.md#six-studies-in-a-disconnected-arm64-container).
The longest script, `small_shapes`, took 187 s. The checks used
independent numerical fixtures and included failure paths. They do
not clear [withheld methods](../methods/discrepancies.md).

### Repeat with the diagnostic reader

At `8a8929075b0b022dc390ef0e37a1f3bcb488c44c` we ran the
same three groups using the [first new image](rebuild.md#offline-builds-with-diagnostic-pages).
Each script again had its own container limited to one CPU and 1 GiB.
The guest had only loopback, an empty routing table and no swap.
Each launch reported the same lack of separate swap control.

| Group | Passed | Failed | Skipped | Wall seconds |
| --- | ---: | ---: | ---: | ---: |
| REST and scientific studies | 63 | 0 | 0 | 767 |
| Estimators | 23 | 0 | 0 | 1,059 |
| Distributions | 11 | 0 | 0 | 567 |

All 97 scripts completed in 2,393 s, including startup and shutdown.
Individual times ranged from 1 s for `differences` to 174 s for
`small_shapes` at whole-second resolution. We checked the ordered
list, exit statuses, start and finish records and error output against
the dispatcher. These runs precede the [decimal display change](../methods/interpretation.md#check-a-small-decimal-after-import).
The `formats` script at this revision checked the imported sample
and typed digest. The later regression also reads each saved page.

### Repeat with corrected decimal fields

At `5cd82433b4cb29a7850dba7eaaffa7173e0f55e5`, each script ran on the
[first image](rebuild.md#offline-builds-with-corrected-decimals) in
a fresh, read-only Linux arm64 container. Each had one CPU,
1 GiB and no external interface. The guest had no route or swap.
The only standard error was the warning about swap control.
We checked ordered completion, status and timing for each process.

| Group | Passed | Failed | Skipped | Wall seconds |
| --- | ---: | ---: | ---: | ---: |
| REST and scientific studies | 63 | 0 | 0 | 805 |
| Estimators | 23 | 0 | 0 | 1,073 |
| Distributions | 11 | 0 | 0 | 556 |

All 97 scripts completed in 2,434 s including startup and shutdown.
Individual times ranged from 1 s (`differences`) to 173 s
(`small_shapes`), recorded to whole seconds.
This run includes the fixed-point display checks. It predates
the preservation of null reasons on direct copies and the
source offset on a conversion to a timestamp.

### Repeat one script

Use a clean copy of the tested revision. Follow the
[offline image procedure](../operations/hosting.md#rebuild-a-container-without-network-access)
in a disposable Linux guest after acquiring all inputs. Set `image`
to the verified local image ID. Set `standards` to the absolute path
of the four verified [reference files](../../tests/science/strd.json).
Set `validator` to a separate absolute directory containing only
the extracted, hash-verified `jsonschema-rs` wheel for this target
from the [test tool lock](../../tests/maintenance/requirements.txt).
This client dependency stays outside the application image. Use
directories readable by UID 65532. Disconnect external networking
before running.

```sh
set -eu
test "$(ls /sys/class/net)" = lo
test -z "$(ip route)"
test "$(wc -l < /proc/swaps)" -eq 1
test "$(docker image inspect -f '{{.Id}}' "$image")" = "$image"
suite=interface
set -- --rm --pull=never --read-only --network=none --cpus=1 \
  --user=65532:65532 --memory=1g --pids-limit=72 --cap-drop=ALL \
  --security-opt=no-new-privileges --name "lite-compute-dev-$suite" \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=3500m,mode=1777 \
  --workdir=/trial --entrypoint=/app/python/bin/python3
for part in tests workers packaging testdata web examples
do
  set -- "$@" --mount "type=bind,src=$PWD/$part,dst=/trial/$part,readonly"
done
docker run "$@" --env LC_OFFLINE=1 --env LC_STRD=/standards \
  --env PYTHONPATH=/validator \
  --mount "type=bind,src=$standards,dst=/standards,readonly" \
  --mount "type=bind,src=$validator,dst=/validator,readonly" \
  "$image" -B "tests/contract/$suite.py" /app/litecompute
```

For the full comparison, repeat with each literal script name in
`contracts rest`, `contracts estimators` and `contracts distributions`
from the dispatcher. Record the exit status and elapsed time for each.
Preserve failures and keep individual test logs private. A missing
script or a partial group leaves this check incomplete.

## Recovery with unchanged calculation code

We ran the [paired procedure](#reproduce-the-paired-test) in a Linux
arm64 guest with only loopback, no active swap and an ext4 volume
with 3,281,964 KiB available. The test scripts came from `723be15`.
The single-build runs used the [new image](rebuild.md#two-further-offline-builds-on-linux-arm64)
alone. The other runs upgraded from `6cd644f` and restored the older
image with its matching backup. Both services used one CPU and 1 GiB.
Tests were sequential. No external deployment or provider was involved.

| Local revision | Docker image ID |
| --- | --- |
| `6cd644f` | `7ad12ca910a6d060cb85b809470064d07ffd594e4a6730b1fc69634528da5bd7` |
| `723be15` | `224f3528a73b0d36e4c8c5027309529be50dabd9174b449325d7f97c551b7a95` |

**One interrupted test.** Before the browser upgrade, the driver
located an element and the page replaced it before the driver could
read its visibility. This first attempt stopped with a stale element
error, before completing a visit or trying the update. It supplies
no timing or replay result. A fresh attempt with the same images
and unchanged scripts finished. The table covers completed runs.
The [driver test](../../tests/maintenance/driver_reads.py) at `ec2c0c8`
reproduces this narrow failure. The updated driver repeats only the
lookup on that error, within the original deadline. It never repeats
a click or field entry.

Time is in seconds. The first REST replacement follows interruption.
The second includes backup. The browser update measures startup after
backup. Browser visits cover the three studies and the separate replay
after rollback.

| Completed trial | Ready | First replacement | Second replacement or browser update | Rollback | Peak service bytes | Browser study / replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-723be15.jsonl) | 0.658 | 1.044 | 2.489 | 2.486 | 230,678,528 | — |
| [REST upgrade](hosted-723be15.jsonl) | 0.668 | 0.796 | 2.285 | 2.291 | 243,798,016 | — |
| [Chromium](browser-current-723be15.jsonl) | 0.948 | — | 0.968 | 0.939 | 184,762,368 | 12.793 / 12.595 |
| [Chromium upgrade, retry](browser-upgrade-723be15.jsonl) | 0.870 | — | 0.925 | 0.922 | 181,370,880 | 13.169 / 12.422 |

Across 14 service lifetimes and 7,122 readings, the sampled windows
covered 219.128 s and 182.304 CPU s. The duration-weighted mean
memory charge was 92,475,765 bytes. Peak worker RSS reached 194,269,184
bytes. The largest simultaneous tracked storage total was 190,459,904
bytes. Separate peaks were 26,116,096 bytes for scratch, 19,857,408 for
staging and 57,344 for the journal. The two REST backups were 140,398,726
bytes in 0.885 s and 101,677,068 bytes in 0.559 s respectively. The
second trial added the large boundary fixtures after backup.

Chromium 159.0.8154.58 ran outside the service cgroup. Browser and
driver tree RSS reached 1,082,118,144 bytes. The first single-build
browser visit sent 1,648,261 request body bytes and received 22,649,081
response body bytes. These local transfers exclude protocol overhead.
Both REST trials exercised 20 identical submissions, four queued jobs
revalidated after restart, cancellation, 125,000 versus 125,001 rows
and the width and cell limits. Acknowledgment took at most 7.32 ms
and execution stopped within 10.60 ms.

At upgrade the environment changed first in all three studies.
Every calculation retained 27 of 27 result hashes. Repeating on
the new image gave exact matches, as did replay after restoring the
older snapshot. The [verifier](../../tests/maintenance/evidence.py)
checks the image pair, the worker and runtime sources in Git, the
[timed reference digests](performance.md#six-studies-in-a-disconnected-arm64-container)
and the browser counts. It keeps the [earlier changed-code
case](#recovery-with-the-same-study-recipes-and-new-implementation-digests)
separate. The two browser files omit the null replay field on initial
visits. They retain every replay verdict. Run
`python3 -IB tests/maintenance/evidence.py` on the complete history to review these
records and the 16 deliberately altered update cases.

## Recovery with the diagnostic reader

The first [offline build](rebuild.md#offline-builds-with-diagnostic-pages)
of `8a89290` ran on Linux arm64 with one CPU, 1 GiB, no swap and no
external route. The test volume had 3,281,964 KiB free. In the two
upgrade trials we started from `723be15`. Each upgrade retained the
database format. A, B and C first differed at the environment, retained
all 27 result hashes and matched on repeat. Recovery from backup gave
exact matches on the original build.

Times are seconds. The two REST replacement measurements cover recovery
from interruption and an update including backup. Chromium runs outside
the service limit. Its update starts after backup.

| Trial | Ready | Recovery | Update | Rollback | Peak service bytes | Browser study / replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-8a89290.jsonl) | 0.672 | 0.923 | 1.967 | 2.116 | 232,243,200 | — |
| [REST upgrade](hosted-8a89290.jsonl) | 0.613 | 0.731 | 1.994 | 2.491 | 245,161,984 | — |
| [Chromium](browser-current-8a89290.jsonl) | 0.876 | — | 0.651 | 0.808 | 178,188,288 | 12.019 / 11.204 |
| [Chromium upgrade](browser-upgrade-8a89290.jsonl) | 0.802 | — | 0.832 | 0.856 | 180,162,560 | 11.905 / 11.541 |

On a fresh library, REST took 0.076, 2.925 and 4.889 s for A, B and
C, including 0.033, 2.278 and 3.906 s for the fits. Before export,
the browser workflows took 0.872, 3.558 and 5.602 s. The client and
driver together peaked at 1,091,653,632 RSS bytes across both trials.

The 14 service lifetimes yielded 6,695 readings in 199.063 s with
165.782 CPU s. The weighted mean memory charge was 88,482,290 bytes.
Worker RSS peaked at 195,502,080 bytes. Maximum tracked storage was
192,958,464 bytes, with separate peaks of 26,116,096 scratch,
20,545,536 staging and 57,344 journal bytes. The REST snapshots
were 140,398,726 bytes in 0.761 s and 101,677,068 bytes in 0.577 s.
Both trials exercised the input limits, 20 duplicate submissions
and four queued jobs. The slower cancellation took 7.86 ms for
acknowledgment and 11.40 ms to stop.

## Recovering the same studies after the decimal fix

We repeated the four trials on the first [image with corrected
decimals](rebuild.md#offline-builds-with-corrected-decimals),
`5cd8243`. The upgrade started from `8a89290`. The same small Linux
guest, empty volume capacity, interruption points and timing conventions
apply. No external route or swap was available. Times are seconds.

| Trial | Ready | Recovery | Update | Rollback | Peak service bytes | Browser study / replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-5cd8243.jsonl) | 0.571 | 0.927 | 1.814 | 2.093 | 229,507,072 | — |
| [REST upgrade](hosted-5cd8243.jsonl) | 0.583 | 0.735 | 2.162 | 1.912 | 252,538,880 | — |
| [Chromium](browser-current-5cd8243.jsonl) | 0.688 | — | 0.577 | 0.706 | 177,844,224 | 11.534 / 10.915 |
| [Chromium upgrade](browser-upgrade-5cd8243.jsonl) | 0.792 | — | 0.759 | 0.777 | 179,548,160 | 11.668 / 11.320 |

The new worker returns fixed-point text at the declared scale. Its code
hash changed. The [evidence check](../../tests/maintenance/evidence.py)
requires a different replay explanation from the previous trial.

| Study | First difference | Changed implementations | Retained hashes | Repeat after upgrade |
| --- | --- | --- | ---: | --- |
| A | Environment | None | 27/27 | Exact |
| B | Parser | Parser, transform, method | 24/27 | Exact |
| C | Parser | Parser, method | 25/27 | Exact |

The numerical results were unchanged. All three matched exactly on
rollback. No schema change was required. On macOS arm64 a separate
[five-run test](../../tests/contract/decimal_upgrade.py) from `633e847`
verified 21,996,560 bytes. It reproduced two failed record reads and a
failed comparison on the original build, checked all three after update
and reproduced the original limitations after restore.

In the single-build trial REST took 0.057, 2.548 and 4.656 s for
A, B and C. The fits accounted for 0.027, 1.979 and 3.715 s. The
browser visits through results took 0.800, 3.247 and 5.677 s. That
first visit sent 1,648,261 request body bytes and received 22,725,927
response body bytes including exports. Client and driver RSS peaked
separately at 1,077,649,408 bytes across all visits.

Across 14 service lifetimes the meter recorded 6,634 readings in
196.001 s and 163.635 CPU s. Mean charged memory was 90,341,961
bytes, weighted by duration. Peak worker RSS was 194,936,832 bytes.
Tracked storage reached 185,937,920 bytes. Independent maxima were
26,116,096 bytes for scratch, 19,857,408 for staging and 57,344 for
the journal. After rollback and replay the single-build library held
160,326,709 saved bytes with no staging or scratch left. The REST
backups were 140,398,726 bytes in 0.662 s and 101,677,068 bytes in
0.524 s. With one heavy slot and four waiting jobs, each trial tested
20 duplicate submissions. The slower acknowledgment took 6.13 ms and
the job stopped within 8.85 ms. Both trials checked the row, width
and cell boundaries and revalidated four jobs on restart.

## Recovering after a change to field annotations

The [first corrected build](rebuild.md#offline-builds-with-field-annotations)
at `06b8831` ran in the same Linux arm64 guest with only loopback
and an empty swap list. The service had one CPU and 1 GiB including
workers. We repeated both single-build trials and both upgrades from
`5cd8243`. Intervals are seconds. Recovery covers the interruption
and first replacement. Update covers the second replacement.

| Trial | Ready | Recovery | Update | Rollback | Peak service bytes | Browser study / replay |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [REST](hosted-current-06b8831.jsonl) | 0.622 | 0.949 | 2.016 | 1.958 | 220,618,752 | — |
| [REST upgrade](hosted-06b8831.jsonl) | 0.616 | 0.802 | 2.116 | 2.085 | 229,715,968 | — |
| [Chromium](browser-current-06b8831.jsonl) | 0.690 | — | 0.779 | 0.760 | 178,659,328 | 11.577 / 11.102 |
| [Chromium upgrade](browser-upgrade-06b8831.jsonl) | 0.767 | — | 0.806 | 0.986 | 179,077,120 | 11.556 / 10.915 |

No migration was needed. The REST update kept all 27 result hashes
on Motion and Factorial, and 26 on Assay. Only the preparation
implementation changed in Assay. The recorded estimates matched.
All three changed execution environments, and a second run on the
updated build matched exactly. Replaying on the restored original
also matched. See [which records need review](../api.md#reviewing-copied-fields-and-time-offsets)
before reusing a direct copy or timestamp conversion.

In the single-build trial, REST answers took 0.058, 2.645 and 4.767 s
for Motion, Assay and Factorial. The corresponding browser results
appeared in 0.802, 3.326 and 5.602 s per study. Chromium 159.0.8154.58
and the client ran outside the service budget. Their peak RSS across
the visits was 1,081,745,408 bytes.

The service meter recorded 6,620 samples over 194.157 s across
14 lifetimes, excluding downtime. The service used 161.366 CPU s
during these windows, plus 0.856 s before sampling. Time-weighted
memory averaged 86,352,323 bytes. One worker reached 193,847,296
bytes RSS. The tracked files peaked at 187,420,672 bytes, with
separate peaks of 26,116,096 for scratch, 19,857,408 for staging and
57,344 for the journal. The single-build trial ended with 160,326,709
saved bytes and zero reserved, scratch and staging bytes. The two REST
backups were 140,398,726 and 101,677,068 bytes in 0.674 and 0.561 s.

Both REST trials exercised 125,000 design rows, rejection of 125,001,
the 128-column input, the 32-column design, the 16-column matrix,
150,000 vector rows and the 1,000,000-cell boundary. With one active
job and four waiting, 20 duplicate requests in each trial produced
one job per key. The slower cancellation acknowledgment took 7.76 ms
and the job stopped within 11.20 ms. Four waiting jobs were revalidated
after interruption. These are local tests. They do not measure hosted
capacity, downtime or network traffic.
