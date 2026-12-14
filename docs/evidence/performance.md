# Resource trials

These are local synthetic observations. The macOS host used an Apple M1 Pro
with ten CPU cores, 16 GiB of RAM and internal SSD, macOS 26.0.1, low power
mode off. The Linux arm64 guest used three virtual CPUs and 4 GiB. Docker
ran the service with no network, one CPU, 1 GiB total memory, 72 tasks
and a read-only image. Its private ext4 data disk started with roughly
3 GiB available. A separate local client shared the loopback namespace
and had its own process and memory accounting. The Apple host ran native
workers with their network sandbox on. No external data source was enabled.
Whole-service outbound isolation was enforced only in the guest.

The filesystems and executable pages could be warm. Each observation used
a new library. Other test loads ran concurrently. The native tests were
not under a cgroup. Neither machine represents the remaining release
hardware tests for an 8 GiB i5-8250U Ubuntu 24.04 laptop, an 8 GiB base
M1 or a four-core 16 GiB x86-64 workstation. Free bytes for the Mac appear
in the raw observations. Do not infer time or memory guarantees for
other machines from these trials.

## Find a measurement

| Question | Local evidence |
| --- | --- |
| How long from launch to a saved answer? | [Motion and Assay in fresh Chrome profiles](#from-launch-to-the-first-saved-result) |
| How do width and selection affect a fit? | [New libraries on Apple silicon](#six-studies-after-preserving-field-annotations-on-apple-silicon) and [a one-CPU Linux service](#six-studies-with-field-annotations-on-linux) |
| Can the sort use disk and clean up? | [1.5 million records](#spill-with-field-annotations-on-apple-silicon) and [10 million records](#thirty-timed-large-tables-and-three-additional-runs) |
| What happens at the memory ceiling? | [Earlier overrun](#buffered-loop-storage-after-windowed-writes) and [dedicated disk trials](#spill-after-verified-original-reads) |
| How much time did backup and recovery take? | [One GiB update and rollback](#one-gib-across-a-change-to-field-annotations) |
| Which resources enter the hosting estimate? | [Service measurements](../operations/hosting.md#local-service-measurements) |

## Recompute

Run from the repository root with Python 3.12 or newer. A missing observation,
inconsistent digest or excessive measurement fails the check. A cold series
has 20 launches. Timed groups have one recorded warm-up and 30 new libraries.
The summary excludes warm-ups and additional drills from timing and
includes them in resource maxima. P95 uses sorted position ⌈0.95 n⌉. The two historical large series each
contain three drills. The checker recognizes only those exact records
as `historicalDrill` and excludes them from new timing evidence. Use the [failed observation check](#measured-worker-limits)
to verify the rejection of a retained over-budget series.

```sh
python3 -B tests/performance/first_report.py docs/evidence/first-mac-249ee0a.jsonl --table
python3 -B tests/performance/report.py docs/evidence/cold-*.jsonl docs/evidence/run-*.jsonl docs/evidence/spill-*.jsonl
```

For fresh observations, run the following commands after building and setting
`exe` as in the [development guide](../maintenance/implementation.md).
Use an isolated Docker host with cgroup v2. The container commands expect
a local test image. Restrict usable space on the disposable test disk and
create an empty file named `synthetic-only` inside an otherwise empty directory
named `lite-compute-dev`. Set `LC_DISPOSABLE_STORAGE` to that directory to
sample allocated blocks. Without it each trial uses a new Docker volume.

```sh
python3 -B tests/performance/workloads.py "$exe"
python3 -B tests/performance/workloads.py lite-compute-dev:local
python3 -B tests/performance/cold.py lite-compute-dev:local
LC_HOSTED_FULL=1 python3 -B tests/performance/hosted.py lite-compute-dev:local
python3 -B tests/performance/spill.py "$exe"
LC_LARGE_DRILL=1 python3 -B tests/performance/spill.py "$exe"
```

Run the last command only with adequate free space for the 5.2 GB raw
fixture, its temporary files, the large-profile reserve and the saved data.
The test writes only to its own temporary library. The two individual
commands exercise the fixture. Use the [series runner](#capture-a-new-spill-series)
for timing and separate large drills. The per-run JSONL contains the source fields,
six stage events and the final resource record. The archived line joins
the source and resource fields, wraps the events in `events` and adds
`revision`, `trial` and `warmup`.

To check the input generator, use an independent traversal of the padded
CSV, without opening a library. These secondary checks were added after
the first timing series. They match both earlier source identities. The
typed output and grouped-sum [references](../../tests/science/spill_reference.py)
were fixed separately. The report rejects a wrong source hash even if the
same wrong hash recurs at every trial, inconsistent stage times or a reset
parent pressure counter.

```sh
python3 -IB tests/science/spill_bytes.py | cmp - testdata/spill-bytes-laptop.json
python3 -IB tests/science/spill_bytes.py --large | cmp - testdata/spill-bytes-large.json
python3 -B tests/performance/guards.py
```

### Check the six input sizes and the timing records

```sh
python3 -IB tests/science/study_bytes.py | cmp - testdata/study-bytes.json
python3 -B tests/performance/guards.py
python3 -B tests/performance/exceeded.py
```

The independent [generator](../../tests/science/study_bytes.py) reads the
two small published CSVs. It constructs the two 50,000-row layouts and
both widths of the full calibration design separately from the timed
client. Each recorded observation must match its size and SHA-256. The
reporter also checks one profile and build across all groups, exact and
projected model consistency, the recorded trial sequence, nonnegative
resource counters and all six timing components. Interval totals may
differ by one microsecond because the client rounds each duration
separately. Readiness has a five-second p95 target. One start for Assay
in `run-linux-4cfe54a.jsonl` reached 5.74534 s. The nearest-rank p95
remained within the target. Empty storage must fit 10 MiB every time.
Only the historical `f301b41` and `a365502` series lack admission records.

### Capture and verify the six studies

Use an executable built from the revision under test. Set `work` to a new
directory outside the checkout. Choose the native or container command,
then read the new file with the same measurement code.

```sh
python3 -B tests/performance/workloads.py "$exe" --trials 30 > "$work/native.jsonl"
python3 -B tests/performance/report.py --require-current "$work/native.jsonl"
python3 -B tests/performance/workloads.py lite-compute-dev:local --trials 30 > "$work/small.jsonl"
python3 -B tests/performance/report.py --require-current "$work/small.jsonl"
```

For each of the 186 observations, keep the executable SHA-256, target
and the digest of the [measurement sources](../../tests/performance/journey_integrity.py).
The guest resolves a local image before starting each trial and uses that
image ID for both service and client. Neither can pull a missing image.
The reader checks the complete trial order, the six independent input
identities and the exact Motion and 50,000-record results. A shared
timing and resource observation cannot count twice under new trial numbers.

The Welch and both regression runs also retain their numerical answers.
[Independent calculations](../../tests/performance/timed_answers.py)
check these against the [Welch reference](../../tests/science/reference.tsv),
the orthogonal design and the [three coefficient tails](../../tests/science/factorial_tails.tsv).
They check the sign, counts, units, undefined fields and the original
precision rules. For example, the three orthogonal columns give residual
sum of squares 120,000 and total sum of squares 1,680,000. Each estimated
coefficient has standard error 1/√119997. The reader also reconstructs
the [binary64 result digest](../../tests/performance/estimate_digest.py).
A plausible answer with a different digest and an internally consistent
digest for a wrong answer both fail.

The earlier 18 series at nine revisions did not retain these answer
objects. Recheck the [archived identities](../../tests/performance/journey_history.json)
without `--require-current`. Seventeen series met their limits. The
[eighteenth](exceeded-mac-96218f9.jsonl) still exceeds the six-second
regression target with a p95 of 6.808153 s. Run
`python3 -B tests/performance/exceeded.py` to check that failure.
The inventory recognizes those exact records. It cannot recover absent
measurements or independently authenticate a capture. Check the source
revision and executable digest against the build record before relying
on a report.

### Check a short memory peak

The sampled total is the sum of the coordinator and its workers at one
instant. A short burst can fall between samples. For the six studies,
also check the maximum recorded for an individual process on macOS and
the worker high-water RSS on Linux. From `fdc0cb6`, either a sampled sum
or a recorded process peak above the study ceiling fails the report.
Keep both values. Adding maxima from different instants would count
memory that may never have been resident together.

For instance, a worker reaching 513 MiB in Assay exceeds the 512 MiB
study limit even if the sampled peak is lower and the 704 MiB heavy
reservation holds. The service cgroup has its own ceiling, which includes
page cache. A passing observation still cannot exclude an unobserved
burst across several processes. Run `python3 -B tests/performance/guards.py`
to check the limit and one byte above it on the warm-up, first and last
timed trials of both profiles.

### Capture a new spill series

Use a build stamped with its full Git revision. The runner checks the
Go build ID, hashes the executable and measurement code, and starts
a new process and library per trial. Redirect output to a **new** file
in private test storage. Recompute the report there. An interruption
or an incomplete warm-up cannot produce a passing report. With `--smoke`
the runner stops after one trial and makes no series assessment.
Allow 31 fresh libraries in succession for the laptop. With `--large`
the runner measures three additional full drills for **34 fresh libraries**.
Each uses a new process and freshly generated input. Read `extraDrills`
for trials 31, 32 and 33 individually. Only trials 1 through 30 enter the
median, p95 and CPU sum. Check all 34 for resource use and cleanup.
The time to reject a dense model appears in the third stage event.
A late stage, scratch above the profile cap or a process high-water mark
above the application budget fails the series. Each large source is
about 5.2 GB. Budget for repeated writes during generation, upload,
validation and sorting. Check free space and system load first.

```sh
python3 -B tests/performance/spill_series.py "$exe" > "$work/native.jsonl"
python3 -B tests/performance/report.py "$work/native.jsonl"
python3 -B tests/performance/spill_series.py "$exe" --large > "$work/large.jsonl"
python3 -B tests/performance/report.py --require-drills "$work/large.jsonl"
```

Keep `--require-drills` for the large result. Without it the reader can
also inspect an earlier timing series of 31 launches or one of two
archived three-run exercises. Neither qualifies as a full set of drills.
Do not relabel earlier timings to fill an incomplete file.

The Docker variant requires a disposable local Linux cgroup v2 guest
with the cgroupfs driver, the image already present, no swap and
`LC_DISPOSABLE_STORAGE` set on a separate test volume with at least
5 GiB free. Make the test directory private and provide the marker
described above. The launcher needs permission to create one child
directory per trial writable by UID 65532. Only that directory and
the read-only test inputs are mounted. The container gets two CPUs,
a 1 GiB maximum, its own cgroup namespace and no network.

For `--large` provide at least 33 GiB free per trial and a dedicated
four-core x86-64 machine with 16 GiB of RAM and local SSD. Docker limits
the container to four CPUs and 8 GiB. The test reads the CPU quota,
period, allowed CPU count and memory limit from the private namespace.
The data generator and client share the container allowance. Do not
combine `--large` with `--reclaim`. The laptop pressure threshold
applies only to its one-GiB study. A successful native run cannot
establish Linux containment or workstation performance.

```sh
python3 -B tests/performance/spill_series.py lite-compute-dev:local > "$work/maximum.jsonl"
python3 -B tests/performance/report.py "$work/maximum.jsonl"
python3 -B tests/performance/spill_series.py lite-compute-dev:local --large > "$work/workstation.jsonl"
python3 -B tests/performance/report.py --require-drills "$work/workstation.jsonl"
```

To reproduce the [earlier reclaim test](#spill-with-earlier-reclaim)
use a separate file and add `--reclaim` to the runner. A dedicated,
otherwise empty parent `/sys/fs/cgroup/lite-compute-dev-spill` with
the memory controller enabled and `memory.high` set to 939524096
must already exist in the guest. The script reads that setting and
the local counters before and after each trial. It never changes
host policy. Keep the two series separate even if one fails.

## Cold starts

* [ba38ad6](cold-ba38ad6.jsonl) with harness `be0986e`. Median 1.890 s,
  p95 2.050 s, maximum 2.303 s. After 300 s idle, RSS 25,149,440 bytes,
  CPU 0.048% of one core.
* [f301b41](cold-f301b41.jsonl) with the same harness. Median 0.538 s,
  p95 0.555 s, maximum 0.758 s. Idle RSS 31,182,848 bytes, CPU 0.043%.
  Both idle probes required the coordinator to be the only process.

* [184f487](cold-184f487.jsonl) on the isolated Linux arm64 guest.
  Median 0.685 s, p95 1.159 s, maximum 2.116 s. Over 300.007 s the
  idle coordinator used 0.125938 CPU seconds (0.042% of one CPU).
  RSS was 32,391,168 bytes and the cgroup charged 23,928,832 bytes at
  the end of the interval. Startup during the 20 trials reached a
  maximum cgroup peak of 52,047,872 bytes. The empty catalogue used
  102,400 bytes. The idle probe found only the coordinator at both
  ends. The guest had no swap. Other local build and test work ran
  concurrently. This is a launch measurement only. The older rank
  and Fisher procedures in this image are [retired](../methods/small-probabilities.md).

* [08612c0](cold-08612c0.jsonl) repeated the 20 starts on the same isolated
  guest with other compilation and test work in progress. Median 0.936 s,
  p95 2.002 s, maximum 4.365 s. The empty catalogue used 102,400 bytes and
  peak cgroup use was 52,031,488 bytes. After 300.001 s idle, coordinator
  RSS was 31,682,560 bytes and the cgroup accounted for 23,371,776 bytes.
  The coordinator was the only process at both samples. It used 0.180147
  CPU seconds (0.060% of one core). This trial measured launch and idle
  operation only. See [earlier numerical contracts](../methods/compatibility.md)
  before interpreting saved results.

* [8463f08](cold-8463f08.jsonl) on Linux arm64 used Docker image
  `767c88a51e42c51b0f765be22080e15eb5c8f36de3a22e661d7d51b72a9705db`.
  On the same guest with concurrent tests, 20 starts took a median of
  0.987 s, p95 2.062 s and maximum 2.391 s. Peak cgroup charge was
  51,838,976 bytes. The last launch stayed idle for 300.002 s with
  just the coordinator at both samples. It used 0.152923 CPU seconds
  (0.051% of one core). Final RSS was 28,909,568 bytes and the cgroup
  charged 23,035,904 bytes. The maximum allocated size of the empty
  library including temporary files was 110,592 bytes.

### Paired worker memory readings

The initial series at `a20f77f` stopped after launch three. Readiness
succeeded, but a service measurement was incomplete. A diagnostic
initially retained every library, then failed at the 34th readiness
check. A second diagnostic removed each temporary library before
the next launch. Among 70 launches one report showed resident worker
memory 8,192 bytes above the sampled high-water mark. The two observations
came from separate files read at different instants.

The sampler at `29a47f6` reads `VmRSS` and `VmHWM` from a single
[Linux process status](https://docs.kernel.org/filesystems/proc.html)
snapshot and rejects inconsistent pairs. Process counts use unique
[control group members](https://docs.kernel.org/admin-guide/cgroup-v2.html#processes).
RSS accounting can be imprecise. Compare the peak charge of the
whole cgroup as well. All 70 diagnostic launches passed with the new
reader and per-launch cleanup. Those checks are separate from the
timed series. The original missing sample cannot be reconstructed.

The new [20 recorded launches](cold-a20f77f.jsonl) used that sampler
and the [same arm64 application image](disconnected.md#sampling-service-lifetimes-during-a-replacement)
in the disconnected VM with warm filesystem caches. Readiness took
0.586 s at the median, 0.647 s at p95 and 0.711 s maximum. Over all
launches including idle, service CPU time since launch summed to
9.733 s. Peak sampled tree RSS was 103,636,992 bytes and the peak
cgroup charge was 52,334,592 bytes. Empty storage reached 110,592
bytes. Only the coordinator remained at both endpoints of the 300.004 s
idle interval. It used 0.347825 CPU seconds, about 0.116% of a core.
Final RSS was 31,256,576 bytes. Final cgroup charge was 22,937,600 bytes.

### Native Apple silicon

[Twenty fresh starts](cold-mac-8463f08.jsonl) at `8463f08` used harness
`d083b71` on the M1 Pro. Median readiness was 0.676 s, p95 0.921 s and
maximum 0.933 s. Measurement starts before invoking the service and
includes initialization and the first successful loopback readiness
response. At least 15,539,335,168 bytes were available before launch.
The empty library took 102,400 allocated bytes. Maximum ready RSS was
37,896,192 bytes. The highest per-process high-water mark was 64,307,200
bytes. Child CPU time over all 20 trials including idle was 11.417 s.

During 300.912 s of idle observation on the last start, 301 samples
found no remaining child. Service RSS peaked at 35,651,584 bytes and
ended at 17,219,584 bytes. Service user and system CPU together took
0.099348 s or 0.033% of one core. The probe reads the process task
counters and converts Mach ticks with the local timebase. It polls the
service once per second. Shorter activity can occur between samples.
This test has no browser. The host network remained available to the
operator. The application ran local-only with no configured providers.

Run on native Apple silicon with an installed binary and a new output
file in private temporary storage.

```sh
python3 -B tests/performance/native_cold.py "$exe" > "$work/native-cold.jsonl"
python3 -B tests/performance/report.py "$work/native-cold.jsonl"
```

The startup verifier pairs every launch with a resource record and
recomputes the maximum, p95 and idle CPU fraction. It rejects missing
observations, mixed builds in native measurements, invalid counters
and excessive memory. Historical Linux records lack individual build
IDs and report the allocated catalogue, journal, objects, staging
and scratch separately.

### Apple silicon after the fitted comparison update

The [20 native starts](cold-mac-a20f77f.jsonl) at `a20f77f` used the
same 16 GiB M1 Pro with the laptop profile. The executable digest was
`1c10d404745f007ffd964cd0b5ed7787f44e73739266e2b223bec1ba433db27e`.
The host had at least 14,076,588,032 free bytes. Each empty library
used 102,400 bytes. Readiness took 0.520 s at the median and 0.663 s at
p95, with a maximum of 0.739 s. The highest ready RSS was 31,703,040
bytes. The highest process high-water mark was 63,930,368 bytes.
Cumulative subprocess CPU time including idle was 10.458 s.

Across 300 samples in 300.065 s after the final launch, the monitor
observed no worker. Coordinator RSS peaked at 30,146,560 bytes during
this period and ended at 16,203,776 bytes. Total idle CPU time was
0.138963 s, about 0.046% of one core. No browser, no configured provider
and loopback only for LiteCompute. Other tests ran concurrently.
The host could reach the network and filesystem caches were retained.

### Startup after adding the diagnostic overview

At `4a083817ccb887bf202183445d74613e15b21148` we started 20 fresh
libraries on each platform. Each last launch included a five-minute idle
interval. Both startup and idle tests passed. The host was a 16 GiB
M1 Pro with other checks running. We left power settings and filesystem
caches unchanged. The guest used a dedicated volume in the same
[disconnected configuration](disconnected.md#recovery-with-full-diagnostic-navigation).
The macOS service used loopback with host networking available.

| Measurement | [One-CPU Linux arm64 container](cold-4a08381.jsonl) | [Native macOS arm64](cold-mac-4a08381.jsonl) |
| --- | ---: | ---: |
| Readiness median / p95 / maximum, s | 0.624 / 0.660 / 0.665 | 0.654 / 1.045 / 1.167 |
| Maximum empty library bytes | 110,592 | 102,400 |
| Total CPU s including idle | 9.903 | 11.702 |
| Idle s | 300.006 | 300.013 |
| Idle CPU s | 0.13548 | 0.08046 |
| Idle % of one CPU | 0.0452 | 0.0268 |
| Final RSS bytes | 31,203,328 | 16,203,776 |

The Linux cgroup peaked at 51,138,560 bytes during startup and ended at
22,773,760 bytes. At both idle checks only the coordinator remained.
On macOS the child process high-water mark reached 64,045,056 bytes
across all launches. The idle sampler saw no worker in 300 readings and
a peak of 31,850,496 bytes RSS. The executable SHA-256 was
`b4517617d94a719450e3becce58a1af470911243d94137b16452cbd29a4c094e`.
Recompute with `python3 -B tests/performance/report.py docs/evidence/cold*-4a08381.jsonl`.

## Baseline timings

The [Linux](run-linux-f301b41.jsonl) and [macOS](run-mac-f301b41.jsonl)
runs used service `f301b41f1f4ad2143fdd5fef9c0ff40bbffa3f5a` with harness
`313e7fd`. The Mac executable SHA-256 was
`113c77d776a74085d2078cbbb8b305a302c26833f4f53d786c01f8aa701e0919`.
The Linux image manifest SHA-256 was
`3391292438c6c84e3f37d5cfd572c23709af499b82a1d0d91f6c9d26e89bf1b7`.
These timings precede the [solver correction](../methods/factorial.md)
and full rebuilding of materialized inputs during replay. Keep them as
the development baseline only. All 372 observations finished, including
12 warm-ups. Each result matched the original build's reference assertions
and same-host core digest.

"Answer" includes upload, freeze, any transformations, preview and persisted
result. Fit includes preview. The round trip includes export and replay.
Times show median / p95 seconds. CPU is cumulative seconds for the 30 timed
runs, including startup. Resource columns are maximum MiB. RSS sums can
double-count shared pages. A zero scratch sample can miss short operations.
Linux steady bytes are logical and native steady bytes use allocated blocks.
Use the raw files for CPU and memory details, freeze times and individual maxima.

| Profile | Study | Answer | Fit | Round trip | CPU | RSS | Cgroup | Added steady | Scratch |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| small | A | 0.060 / 0.125 | 0.029 / 0.047 | 0.042 / 0.070 | 16.58 | 94.78 | 45.19 | 0.02 | 0.00 |
| small | B | 2.456 / 2.999 | 1.940 / 2.396 | 1.844 / 2.150 | 145.09 | 136.15 | 96.16 | 0.02 | 0.01 |
| small | legacy | 1.303 / 1.562 | 0.978 / 1.091 | 0.709 / 0.849 | 73.48 | 167.46 | 189.43 | 18.52 | 8.15 |
| small | near-limit | 2.044 / 2.266 | 1.455 / 1.653 | 0.977 / 1.147 | 105.7 | 257.52 | 264.34 | 24.23 | 8.15 |
| small | C | 4.862 / 5.345 | 3.872 / 4.301 | 3.600 / 4.228 | 268.8 | 180.90 | 186.15 | 46.42 | 25.64 |
| small | C64 | 6.504 / 7.849 | 3.879 / 4.413 | 3.631 / 4.262 | 325.52 | 181.18 | 199.83 | 60.34 | 33.25 |
| laptop | A | 0.119 / 0.152 | 0.067 / 0.081 | 0.060 / 0.074 | 17.42 | 50.72 | — | 0.03 | 0.00 |
| laptop | B | 2.704 / 3.486 | 2.064 / 2.877 | 1.892 / 2.525 | 154.16 | 154.83 | — | 0.08 | 0.01 |
| laptop | legacy | 1.286 / 1.497 | 0.959 / 1.053 | 0.681 / 1.143 | 71.19 | 222.48 | — | 18.57 | 9.12 |
| laptop | near-limit | 2.008 / 2.655 | 1.422 / 1.624 | 0.933 / 1.084 | 100.93 | 262.88 | — | 24.29 | 8.25 |
| laptop | C | 4.651 / 6.670 | 3.712 / 4.248 | 3.457 / 4.459 | 252.19 | 194.72 | — | 46.31 | 26.47 |
| laptop | C64 | 6.172 / 8.020 | 3.632 / 4.243 | 3.391 / 4.165 | 299.91 | 194.55 | — | 60.24 | 34.02 |

## Repeat after the solver correction

These [Linux](run-linux-a365502.jsonl) and [macOS](run-mac-a365502.jsonl)
trials use `a365502865d3f4b7e1730a3c41b4c2b7fbaa3604`, including its full
source rebuild. The Mac executable SHA-256 is
`bfdefb9f24bcc27c8fdbc86ed0c62162a5bdc30839f14bedaf9fdaa08b10443d`.
The Linux image manifest SHA-256 is
`8c969fef4aff675b0136772142ee216f4fa8dc9c8d3646e1a278740eea367a7e`.
Both series ran concurrently on the same physical host. The units, sampling
conventions and limitations above still apply. All 372 observations completed
with no contract failures, including 12 warm-ups. Every timed group was
within the tested p95 bounds. A single laptop C64 fit took 6.083 s.
The CPU column sums the 30 timed trials. The largest small-service cgroup
peak was 267,456,512 bytes for the near-limit input.

| Profile | Study | Answer | Fit | Round trip | CPU | RSS | Cgroup | Added steady | Scratch |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| small | A | 0.055 / 0.173 | 0.027 / 0.069 | 0.041 / 0.118 | 16.93 | 94.23 | 46.03 | 0.02 | 0.00 |
| small | B | 2.455 / 2.683 | 1.931 / 2.141 | 2.157 / 2.442 | 150.62 | 137.10 | 95.21 | 0.03 | 0.02 |
| small | legacy | 1.281 / 1.420 | 0.947 / 1.045 | 0.990 / 1.154 | 80.44 | 169.62 | 172.70 | 18.53 | 8.15 |
| small | near-limit | 1.989 / 2.143 | 1.421 / 1.494 | 1.490 / 1.571 | 115.76 | 251.81 | 255.07 | 24.24 | 8.15 |
| small | C | 4.840 / 5.275 | 3.896 / 4.253 | 4.673 / 4.967 | 297.82 | 182.66 | 182.08 | 39.84 | 22.72 |
| small | C64 | 6.384 / 6.992 | 3.844 / 4.193 | 6.341 / 6.750 | 396.56 | 182.15 | 197.54 | 53.77 | 33.28 |
| laptop | A | 0.116 / 0.183 | 0.065 / 0.098 | 0.076 / 0.089 | 17.76 | 50.70 | — | 0.07 | 0.00 |
| laptop | B | 2.614 / 2.866 | 2.001 / 2.152 | 2.198 / 2.365 | 161.93 | 157.73 | — | 0.08 | 0.02 |
| laptop | legacy | 1.230 / 1.320 | 0.914 / 0.997 | 0.930 / 0.974 | 77.62 | 214.67 | — | 18.57 | 8.15 |
| laptop | near-limit | 1.931 / 2.070 | 1.377 / 1.459 | 1.406 / 1.464 | 113.89 | 255.31 | — | 24.29 | 8.15 |
| laptop | C | 4.325 / 5.076 | 3.459 / 4.139 | 3.989 / 4.299 | 269.33 | 199.94 | — | 39.70 | 24.01 |
| laptop | C64 | 5.952 / 7.973 | 3.501 / 5.368 | 5.567 / 7.060 | 367.76 | 200.89 | — | 53.63 | 34.24 |

## Measured worker limits

The [Linux observations](run-linux-96218f9.jsonl) and the [macOS
observations](exceeded-mac-96218f9.jsonl) cover
`96218f98fa4c242e4ea2f2bf92891974b9721529` with harness `e90a908`.
The macOS executable SHA-256 is
`876babf26e8157f93b5025fc975af80d13739750f369ac8ed9b69e29b6a9ce5f`.
The Linux image manifest SHA-256 is
`3fd2a959a0cbd71ac5c0b4d66f3ad5bd58015cdcf40f19eebf077b77c8d50c1f`.
The platforms ran concurrently on the host described above, with other local
builds in progress. All 372 application journeys completed. Each included
a new import, a full fit and a replay without a result cache.

**The laptop timing check failed.** C fits in trials 12 and 29 took
6.808153 and 8.061669 seconds. The first is the 29th ordered value of 30,
above the 6 s p95 limit. The median was 3.933438 s. The 64-column laptop
repeat and both small-service series met their respective limits.
Keep both slow trials. The reporter must exit with status 1 on the Mac data.

```sh
python3 -B tests/performance/report.py docs/evidence/run-linux-96218f9.jsonl
python3 -B tests/performance/report.py docs/evidence/exceeded-mac-96218f9.jsonl
```

Read the columns as in the baseline. Worker is the highest sampled worker
RSS in MiB, including Linux VmHWM samples. The raw macOS high-water field
covers completed child processes of the test client and can include prior
trials. Maximum worker usage relative to the declared allowance was 73.59%
of 320 MiB on the laptop and 73.20% on the small host for the near-limit
example. The other pool peaks were below 25% of 704 MiB. Both C variants used a
three-column design. The largest small-service cgroup peak was 265.37 MiB
including helpers and charged file cache. Neither the application-wide nor
the temporary storage limits were exceeded in these samples.

| Profile | Study | Answer | Fit | Round trip | CPU | RSS | Worker | Cgroup | Steady | Scratch |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | A | 0.071 / 0.280 | 0.033 / 0.097 | 0.059 / 0.188 | 23.73 | 99.30 | 68.79 | 49.23 | 0.02 | 0.00 |
| small | B | 2.841 / 3.593 | 2.182 / 2.712 | 2.437 / 2.925 | 175.10 | 138.39 | 107.36 | 96.66 | 0.04 | 0.02 |
| small | legacy | 1.399 / 2.034 | 1.033 / 1.626 | 1.080 / 1.452 | 94.72 | 228.16 | 199.02 | 218.81 | 18.53 | 8.15 |
| small | near-limit | 2.209 / 2.467 | 1.555 / 1.793 | 1.651 / 3.677 | 142.44 | 262.43 | 234.23 | 265.37 | 24.24 | 8.15 |
| small | C | 5.570 / 8.709 | 4.558 / 7.616 | 5.217 / 7.438 | 360.34 | 182.82 | 152.11 | 181.58 | 39.90 | 22.75 |
| small | C64 | 7.247 / 9.725 | 4.524 / 7.014 | 7.174 / 10.015 | 471.51 | 184.04 | 152.22 | 196.03 | 53.83 | 33.27 |
| laptop | A | 0.128 / 0.171 | 0.069 / 0.095 | 0.086 / 0.129 | 20.93 | 53.77 | 22.53 | — | 0.03 | 0.00 |
| laptop | B | 2.954 / 3.325 | 2.197 / 2.442 | 2.427 / 2.658 | 180.39 | 157.78 | 126.09 | — | 0.09 | 0.02 |
| laptop | legacy | 1.296 / 1.498 | 0.964 / 1.099 | 0.963 / 1.066 | 82.71 | 204.56 | 172.95 | — | 18.57 | 8.15 |
| laptop | near-limit | 2.036 / 2.285 | 1.452 / 1.607 | 1.456 / 2.617 | 120.83 | 266.00 | 235.50 | — | 24.28 | 9.06 |
| laptop | C | 4.828 / 9.045 | 3.933 / 6.808 | 4.433 / 8.774 | 301.04 | 201.86 | 170.64 | — | 39.77 | 24.29 |
| laptop | C64 | 6.543 / 10.278 | 3.918 / 5.170 | 6.236 / 7.467 | 403.13 | 200.94 | 170.77 | — | 53.69 | 34.08 |

## Repeated fits after reducing input copies

Revision `4cfe54a2c8766c8562c6864b3a8aac342222cb75` passed the measured
limits for all six groups on both machines described above. Each group
has one warm-up and 30 measured journeys, 372 in total. Each used fresh
application storage. The Linux image ID is
`3476271ae492d8773a7c9b114a0997c2b8911a31fff1c01e48efce6d6fb3b3dc`.
The macOS [executable digest](rebuild.md#a-reproducible-bundle-can-still-include-the-wrong-files)
also matched a separate clean build. Other test and build loads ran
concurrently. Keep the earlier failed series in the comparison. These
samples alone cannot attribute the speed difference to a single change.

The reader now batches projected input. Both C fits still used all 120,000
rows, including for the three-column projection of the 64-column example.
The slowest measured wide fit in the small service took 11.799156 s.
Peak cgroup charge over the six series was 284,925,952 bytes. The narrow
and wide C fits used at most 23.69% of the 704 MiB worker allowance on
either machine. The near-limit example reached 72.73% of 320 MiB on
the Mac and 69.44% on Linux. The empty catalogue used 102,400 bytes.

Use `python3 -B tests/performance/report.py docs/evidence/run-*-4cfe54a.jsonl`
to check the raw records and see separate import, export and replay
times. Times below give median / p95 in seconds. CPU is cumulative seconds.
Memory, steady storage and scratch columns give maxima in MiB.

| Profile | Study | Answer | Fit | Round trip | CPU | RSS | Worker | Cgroup | Steady | Scratch |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | A | 0.109 / 0.559 | 0.049 / 0.177 | 0.096 / 0.271 | 38.59 | 97.61 | 70.18 | 49.46 | 0.02 | 0.00 |
| small | B | 3.555 / 8.821 | 2.768 / 7.348 | 2.953 / 5.367 | 253.57 | 137.14 | 107.86 | 96.84 | 0.04 | 0.02 |
| small | legacy | 1.673 / 2.552 | 1.186 / 1.765 | 1.260 / 2.106 | 123.97 | 169.52 | 143.36 | 171.58 | 18.53 | 8.15 |
| small | near-limit | 2.576 / 6.214 | 1.825 / 4.820 | 1.954 / 5.150 | 189.73 | 250.82 | 222.21 | 271.73 | 24.24 | 8.15 |
| small | C | 6.132 / 10.343 | 4.759 / 7.875 | 5.657 / 12.491 | 436.07 | 175.87 | 145.50 | 176.64 | 39.90 | 21.83 |
| small | C64 | 8.594 / 15.873 | 5.325 / 11.033 | 8.134 / 15.687 | 592.17 | 177.34 | 144.94 | 189.10 | 53.83 | 33.29 |
| laptop | A | 0.132 / 0.239 | 0.075 / 0.146 | 0.093 / 0.228 | 21.42 | 54.52 | 22.52 | — | 0.08 | 0.00 |
| laptop | B | 3.089 / 5.549 | 2.300 / 4.482 | 2.536 / 3.647 | 187.81 | 156.30 | 124.69 | — | 0.09 | 0.02 |
| laptop | legacy | 1.352 / 2.058 | 0.994 / 1.565 | 0.996 / 1.511 | 85.98 | 205.14 | 173.92 | — | 18.57 | 9.12 |
| laptop | near-limit | 2.074 / 2.963 | 1.464 / 1.868 | 1.512 / 2.397 | 124.48 | 262.64 | 232.73 | — | 24.28 | 9.06 |
| laptop | C | 4.654 / 6.404 | 3.684 / 5.302 | 4.336 / 6.237 | 281.43 | 192.91 | 165.03 | — | 39.77 | 22.13 |
| laptop | C64 | 6.542 / 9.207 | 3.697 / 5.372 | 6.254 / 7.814 | 387.79 | 192.98 | 166.77 | — | 53.69 | 34.18 |

## Repeated studies with coefficient tail checks

At `8463f08bfdd2a05c97f818a004cbf775417d58d4` all 372 fresh libraries
passed the measured resource and p95 checks. Each group includes one
warm-up, followed by 30 timed journeys. Compare the [one-CPU service](run-linux-8463f08.jsonl)
with the [native laptop measurements](run-mac-8463f08.jsonl). The images
and platforms have the same scope as the cold starts above. The Linux
arm64 image was `767c88a51e42c51b0f765be22080e15eb5c8f36de3a22e661d7d51b72a9705db`.
The macOS executable was `9d123e530a1447d167a6b93393a4da5e2f20e26fa8010308e12e02e2a425f52b`.
Other tests ran concurrently. Both clients used loopback. Only the
Linux container had external networking disabled for the whole service.

All 120,000 rows contributed to both fits at widths 4 and 64. Each
width produced the same core result as the other on its own platform.
The column projection used at most 23.48% of the worker budget on
the Mac and 20.68% in the container. The widest exact CSV reached
71.24% and 70.54%, respectively. The maximum cgroup charge was
271,265,792 bytes. The two platforms had at least 14,993,215,488 and
3,168,825,344 bytes free, respectively. The highest readiness p95
across groups was 1.064 s on macOS and 1.762 s on Linux.

Answer includes import, preparation, preview and fit. Round trip
includes export and uncached replay. Times are median / p95 in seconds.
CPU gives cumulative seconds. RSS, worker, cgroup, steady storage
and scratch give peaks in MiB including warm-ups. Use
`python3 -B tests/performance/report.py docs/evidence/run-*-8463f08.jsonl`
to inspect each stage and the admission comparisons.

| Profile | Study | Answer | Fit | Round trip | CPU | RSS | Worker | Cgroup | Steady | Scratch |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | A | 0.075 / 0.281 | 0.037 / 0.093 | 0.059 / 0.152 | 23.35 | 99.81 | 69.04 | 48.51 | 0.02 | 0.00 |
| small | B | 2.878 / 3.972 | 2.226 / 3.005 | 2.563 / 3.549 | 182.94 | 136.99 | 106.51 | 96.76 | 0.04 | 0.02 |
| small | legacy | 1.428 / 1.766 | 1.046 / 1.391 | 1.116 / 1.545 | 97.33 | 179.63 | 152.86 | 189.06 | 18.53 | 8.15 |
| small | near-limit | 2.166 / 2.978 | 1.507 / 2.100 | 1.616 / 2.682 | 134.29 | 255.25 | 225.72 | 258.70 | 24.24 | 8.15 |
| small | C | 5.152 / 6.760 | 4.126 / 5.682 | 4.863 / 6.575 | 332.28 | 176.14 | 145.61 | 173.63 | 39.90 | 21.83 |
| small | C64 | 6.873 / 9.147 | 4.077 / 5.678 | 6.979 / 8.487 | 442.71 | 176.02 | 145.47 | 189.56 | 53.83 | 33.26 |
| laptop | A | 0.133 / 0.185 | 0.075 / 0.099 | 0.089 / 0.269 | 21.50 | 54.59 | 22.56 | — | 0.03 | 0.00 |
| laptop | B | 3.039 / 3.881 | 2.264 / 2.837 | 2.604 / 3.000 | 185.15 | 156.86 | 124.66 | — | 0.10 | 0.02 |
| laptop | legacy | 1.300 / 1.573 | 0.958 / 1.176 | 0.986 / 1.293 | 84.45 | 197.09 | 167.56 | — | 18.57 | 8.15 |
| laptop | near-limit | 2.091 / 2.668 | 1.481 / 1.830 | 1.519 / 2.006 | 123.96 | 260.59 | 227.97 | — | 24.28 | 8.81 |
| laptop | C | 4.586 / 5.791 | 3.608 / 4.652 | 4.056 / 5.798 | 279.17 | 195.80 | 164.11 | — | 39.77 | 22.26 |
| laptop | C64 | 6.365 / 9.213 | 3.612 / 5.490 | 5.879 / 10.715 | 381.01 | 195.28 | 165.28 | — | 53.69 | 34.11 |

## Repeated studies with verified numeric tokens

Build `6cb0e2002bf2628fd5d885716d0c961280c1f883` recomputed the statistical
result hash before saving each answer. All 372 journeys passed. Each
of six studies used a fresh library for a warm-up and for each of 30
timed runs per platform. The two widths of Factorial gave the same
core digest on each system, including the warm-ups. The Linux and
macOS digests differ. See the [numerical comparison](exchange.md).

* [Linux arm64](run-linux-6cb0e20.jsonl) used the one-CPU, 1 GiB service
  in a disconnected VM. The Docker image was
  `4b2ffb369a7441d7f6e56cae8526d5aeba7b1794b880e8474f248cd41df75172`.
  At least 3,168,825,344 bytes were available. The highest readiness
  p95 was 1.684 s. Peak cgroup charge was 274,935,808 bytes.
* [Native macOS arm64](run-mac-6cb0e20.jsonl) used the laptop profile
  on the same 16 GiB M1 Pro. The executable digest was
  `b9a99805ac71eb6050298bd1ec313e869dba1f8d10ae9627b1b53733c2f1163d`.
  At least 15,531,110,400 bytes were available. The highest readiness
  p95 was 1.218 s. The service used loopback. The OS could still reach
  the network.

Other checks ran concurrently under the existing power policy with
filesystem caches intact. The exact CSV near the size boundary used
73.16% of the Linux worker allowance and 72.08% on macOS. Neither
Factorial width used more than 20.87% on Linux or 23.52% on macOS.
The 64-column Linux fit p95 was 5.987 s. Allow for variation when
repeating this measurement on the reference machines.

Times give median / nearest-rank p95 seconds. Answer covers import through
fit. Round trip covers export and uncached replay. CPU gives cumulative
seconds. Peaks in MiB include the warm-up. Regenerate the summaries with
`python3 -B tests/performance/report.py docs/evidence/run-*-6cb0e20.jsonl`.

| Profile | Study | Answer | Fit | Round trip | CPU | RSS | Worker | Cgroup | Steady | Scratch |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | A | 0.077 / 0.168 | 0.034 / 0.066 | 0.059 / 0.139 | 22.01 | 99.88 | 69.04 | 49.91 | 0.02 | 0.00 |
| small | B | 2.875 / 4.216 | 2.194 / 2.887 | 2.498 / 3.389 | 182.21 | 138.26 | 107.57 | 97.11 | 0.04 | 0.02 |
| small | legacy | 1.390 / 2.342 | 1.028 / 1.843 | 1.101 / 1.346 | 97.23 | 175.42 | 148.13 | 189.66 | 18.53 | 8.15 |
| small | near-limit | 2.196 / 2.886 | 1.555 / 2.237 | 1.641 / 2.264 | 138.12 | 259.89 | 234.11 | 262.20 | 24.24 | 8.15 |
| small | C | 5.090 / 6.646 | 4.058 / 5.221 | 4.857 / 6.162 | 328.12 | 175.76 | 145.95 | 174.55 | 39.90 | 21.83 |
| small | C64 | 6.791 / 10.575 | 4.026 / 5.987 | 6.783 / 8.627 | 446.90 | 177.32 | 146.88 | 189.66 | 53.83 | 33.17 |
| laptop | A | 0.139 / 0.287 | 0.078 / 0.134 | 0.086 / 0.141 | 21.82 | 53.86 | 22.53 | — | 0.09 | 0.00 |
| laptop | B | 3.186 / 4.866 | 2.378 / 3.102 | 2.524 / 3.081 | 188.15 | 155.94 | 124.80 | — | 0.09 | 0.02 |
| laptop | legacy | 1.362 / 1.661 | 0.995 / 1.256 | 0.991 / 1.441 | 85.16 | 212.80 | 181.64 | — | 18.57 | 8.15 |
| laptop | near-limit | 2.098 / 3.405 | 1.484 / 2.341 | 1.507 / 2.070 | 124.99 | 261.59 | 230.66 | — | 24.28 | 9.06 |
| laptop | C | 4.796 / 6.329 | 3.806 / 4.796 | 4.182 / 5.408 | 284.06 | 195.81 | 165.58 | — | 39.77 | 22.26 |
| laptop | C64 | 6.360 / 7.940 | 3.656 / 4.339 | 5.826 / 7.682 | 382.57 | 195.36 | 163.27 | — | 53.69 | 34.09 |

## Repeated studies after the regression scale correction

`796909d8874fddd2b8def3e0997e92bf4c6712b6` ran 372 fresh libraries
across two platforms. Each study had a warm-up and 30 timed repeats.
All six workload checks passed on both platforms. The [transfer](exchange.md)
and repeats agreed on all 186 A–C core digests for the corresponding
platforms. Both Factorial widths returned the same core on a given platform
on every trial. The environmental differences between the two operating
systems remain visible.

* [Linux arm64](run-linux-796909d.jsonl) ran in the disconnected guest with
  Docker image `f7c57a63b2de688db3d84b3e08dda93d7f72a42dab674c4a15afd5e1c0b347db`,
  one CPU, a 1 GiB cap and no swap. The minimum free space reading was
  3,168,825,344 bytes. The largest readiness p95 was 1.396 s.
  Cgroup memory peaked at 265,895,936 bytes.
* [Native macOS arm64](run-mac-796909d.jsonl) used the laptop profile
  on the 16 GiB M1 Pro with executable
  `1e4563f86985d711e6ad9e0e8ca06c1c006d6fb0141df45c989583236c563ea6`.
  At least 10,827,952,128 bytes were free. The highest readiness p95
  was 0.801 s. The service and client used loopback. Host networking
  remained available. There is no cgroup measurement on macOS.

The trials overlapped other checks. Filesystem caches and power settings
were left in place. The near-limit exact input accounted for at most
70.14% of admitted worker memory on Linux and 73.91% on macOS. For the
two Factorial studies the respective upper bounds were 20.70% and 23.67%.
These fractions compare the highest observed worker usage in each
journey with the reserved limit. They give no assurance about other data.

Answer (import through fit), fit (including preview) and round trip
(export plus uncached replay) give median / nearest-rank p95 seconds. CPU gives the sum
of measured CPU seconds over the 30 timed journeys. Peak readings in MiB
include the warm-up. The raw records give separate times for freezing,
export and replay. See [how the sampler works](../../tests/performance/workloads.py).
Recompute with `python3 -B tests/performance/report.py docs/evidence/run-*-796909d.jsonl`.

| Profile | Study | Answer | Fit | Round trip | CPU | RSS | Worker | Cgroup | Steady | Scratch |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | A | 0.065 / 0.142 | 0.031 / 0.083 | 0.055 / 0.098 | 21.31 | 98.72 | 68.81 | 48.25 | 0.02 | 0.00 |
| small | B | 2.729 / 3.419 | 2.118 / 2.548 | 2.396 / 2.901 | 171.76 | 136.76 | 107.68 | 97.91 | 0.04 | 0.02 |
| small | legacy | 1.342 / 1.586 | 1.004 / 1.166 | 1.047 / 1.185 | 87.71 | 167.25 | 137.71 | 185.52 | 18.53 | 8.15 |
| small | near-limit | 2.093 / 2.445 | 1.485 / 1.723 | 1.558 / 1.743 | 127.09 | 254.19 | 224.43 | 253.58 | 24.24 | 8.15 |
| small | C | 4.951 / 5.721 | 3.964 / 4.476 | 4.803 / 5.195 | 310.67 | 177.02 | 145.59 | 174.71 | 39.90 | 21.83 |
| small | C64 | 6.685 / 7.585 | 4.001 / 4.921 | 6.640 / 8.188 | 423.79 | 179.00 | 145.68 | 191.35 | 53.83 | 33.28 |
| laptop | A | 0.125 / 0.161 | 0.065 / 0.099 | 0.086 / 0.107 | 20.86 | 53.95 | 22.48 | — | 0.03 | 0.00 |
| laptop | B | 2.973 / 4.020 | 2.218 / 3.224 | 2.416 / 3.623 | 184.13 | 156.77 | 125.66 | — | 0.09 | 0.02 |
| laptop | legacy | 1.275 / 1.605 | 0.951 / 1.231 | 0.959 / 1.146 | 83.33 | 200.67 | 168.02 | — | 18.57 | 8.15 |
| laptop | near-limit | 2.026 / 2.524 | 1.441 / 1.674 | 1.467 / 1.729 | 122.41 | 267.19 | 236.48 | — | 24.28 | 8.69 |
| laptop | C | 4.363 / 5.341 | 3.424 / 4.333 | 3.944 / 4.700 | 272.03 | 196.23 | 166.62 | — | 39.77 | 21.74 |
| laptop | C64 | 6.026 / 7.154 | 3.452 / 4.305 | 5.658 / 6.453 | 372.70 | 194.81 | 165.06 | — | 53.69 | 34.09 |

## Out-of-core operations

At `f301b41`, every import, filter, 100-key group and sort agreed with
the [independent hashes](../../tests/science/spill_reference.py).
The dense fit failed before allocation. Every scratch check passed.
The profile buffer was 192 MiB for the laptop and 768 MiB for large.
The pressure tests exercised local storage. Replay of these full spill
outputs was not part of this experiment.

The [laptop trials](spill-mac-f301b41.jsonl) used 390,000,070 source bytes,
1.5 million rows and 20 columns. Median / p95 seconds were 17.296 / 18.357
for validation, 4.262 / 4.471 for filtering, 0.242 / 0.262 for grouping and
11.892 / 12.710 for sorting. CPU total 1,041.24 s. Peak sampled RSS was
537,968,640 bytes, scratch 320,163,840 bytes, observed spill 1,900,544
bytes and total allocated library 726,962,176 bytes.

Each [large trial](spill-large-mac-f301b41.jsonl) used 5,200,000,150 bytes,
10 million rows and 40 columns. Time is in seconds. Storage and RSS are
peak sampled bytes. The original generator file outside the library is extra.

| Trial | Validate | Filter | Group | Sort | CPU | RSS | Spill | Scratch | Library |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 204.227 | 45.716 | 0.771 | 146.948 | 381.77 | 1099890688 | 729382912 | 3893497856 | 9474043904 |
| 2 | 219.13 | 49.172 | 0.792 | 149.6 | 394.83 | 1056833536 | 738983936 | 3893137408 | 9466322944 |
| 3 | 204.487 | 46.133 | 0.789 | 137.226 | 384.46 | 1250181120 | 678100992 | 3893854208 | 9461190656 |

## Spill memory under Linux

Two local Docker trials on Linux arm64 exposed an additional constraint
on a busy host. These used the **laptop** profile with a 192 MiB query
buffer, two CPUs and a separate disposable 7 GiB ext4 loop volume. The
worker, service, client and 390,000,070-byte synthetic input generator
shared one network-disabled container, with file cache charged to its
cgroup. This differs from the small-service tests with a separate client.

At `96218f9` the warm-up and first timed observation completed.
The second stopped at the memory assertion after all stage hashes
matched. The original harness stopped before persisting the peak.
An instrumented repeat with `ffad9f1` saved a peak of **1,073,979,392
bytes**, exceeding the 1 GiB gate by 237,568 bytes during upload.
At the sample after upload about 970 MiB was file cache. No out-of-memory
termination was reported. The [interrupted series and repeat](exceeded-spill-96218f9.jsonl)
are separate observations. Do not assign the measured peak to the earlier
failure or use these four rows as a complete timing series.

The [Linux cgroup v2 documentation](https://docs.kernel.org/admin-guide/cgroup-v2.html#memory)
describes possible short excursions past `memory.max` and earlier reclaim
using `memory.high`. A 1 GiB container setting alone did not keep this
workload below the measured ceiling. The resource check applies to every
trial, including warm-up, even when the results are correct. Inspect the
experiment with `python3 -B tests/performance/exceeded.py`.

### Buffered loop storage after windowed writes

The [two trials at 403d624](exceeded-spill-403d624.jsonl) used the same
7 GiB ext4 loop volume backed by a file on virtiofs. The loop device used
buffered I/O. The service synchronized completed 32 MiB windows and
requested that the kernel release them. The warm-up peaked at 846,012,416
bytes. The first timed run reached **1,074,651,136 bytes** by the end of
upload, 909,312 bytes above the ceiling. Both matched the independent
input digest and all four result digests, rejected the dense design,
spilled to disk and left staging and scratch empty.

The post-upload sample charged 1,028,587,520 bytes to file cache and
32,047,104 bytes to anonymous memory. These are point measurements,
not a breakdown at the instant of maximum use. The kernel reported 553
limit events by that point and no out-of-memory kill. Page advice on a
staging file cannot bound the memory charged for a backing file or a
separate client. This storage configuration still fails the ceiling.
The failure check above covers both revisions.

### Direct I/O on the same loop volume

A [second series at 403d624](spill-direct-linux-403d624.jsonl) used the
same ext4 volume with direct I/O enabled on its loop device. The setting
applies to the backing file. Application reads and writes still use the
filesystem cache. The service, client, fixture, 1 GiB limit and two-CPU
allocation were unchanged. There was no earlier reclaim threshold or swap.
The local image ID was
`a828617ae42662913e35d46a2476783afebd3e308489d5f06c51a9d442e6bd01`.
Each row also identifies the executable and measurement code.

All 31 fresh trials matched the input and result digests, used spill,
rejected the dense fit and cleared staging and scratch. Peak cgroup
charge by the end of upload was 619,765,760 bytes. The sort reached
**1,073,741,824 bytes** on all 30 timed runs. This leaves no measured
headroom. The 31 final counters sum to 17,129 max events and zero
out-of-memory events. Do not apply this result to other storage drivers
or discard the buffered-storage failure above.

| Seconds | Median | p95 | Maximum |
| --- | ---: | ---: | ---: |
| Upload | 1.913 | 7.732 | 9.814 |
| Validate and hash | 31.648 | 68.843 | 75.148 |
| Filter | 12.059 | 21.668 | 39.404 |
| Group | 3.306 | 8.831 | 9.164 |
| Sort | 24.306 | 44.861 | 51.561 |

On the 30 timed trials the service and workers used 2,595.219 CPU
seconds in total. Across all launches, sampled tree RSS reached
520,888,320 bytes, worker RSS 489,336,832 bytes, library allocation
722,345,984 bytes and steady storage 423,489,536 bytes. Scratch reached
309,280,768 bytes, including up to 63,016,960 spill bytes. The minimum
starting free space was 7,279,468,544 bytes.

## Spill with earlier reclaim

At `96218f9` we repeated the laptop study with a fresh library and client
each time. Both series include one recorded warm-up followed by 30 timed
trials. All 62 observations matched every expected row count, typed
digest, grouping check and sorted sample. All rejected the dense fit
before allocation, used disk spill and left scratch and staging empty.

The [Linux arm64 series](spill-linux-96218f9.jsonl) used a separate parent
cgroup with `memory.high` set to 939,524,096 bytes (896 MiB). Each fresh
child kept its 1 GiB hard limit. Docker image ID
`3fd2a959a0cbd71ac5c0b4d66f3ad5bd58015cdcf40f19eebf077b77c8d50c1f`,
harness `ffad9f1`. Peak charge including cache, generator, service,
workers and client was **952,246,272 bytes**. The parent recorded
210,863 high events in total, zero max events and zero out-of-memory
events. The kernel may exceed the earlier threshold while reclaiming
pages. These results depend on the separate pressure control. The
failure without it remains open.

The [native macOS series](spill-mac-96218f9.jsonl) ran on the 16 GiB
M1 Pro without cgroup controls. Executable SHA-256
`876babf26e8157f93b5025fc975af80d13739750f369ac8ed9b69e29b6a9ce5f`.
Trials 0–6 used harness `e90a908`, trials 7–30 used `ffad9f1`. That
edit added Linux diagnostics with the same native operations and
timers. Other tests ran on this machine during both series.

Timings are median / p95 / maximum in seconds. Resource peaks include
the warm-up. CPU sums the 30 timed trials.

| Metric | macOS arm64 | Docker Linux arm64 |
| --- | ---: | ---: |
| Upload | 1.357 / 2.557 / 3.005 | 2.394 / 6.692 / 7.596 |
| Validate | 21.239 / 39.484 / 49.087 | 24.845 / 39.743 / 52.252 |
| Filter | 6.723 / 10.439 / 12.898 | 8.440 / 11.224 / 12.770 |
| Group | 2.253 / 3.669 / 7.570 | 2.682 / 4.481 / 4.516 |
| Sort | 17.816 / 27.944 / 30.721 | 19.907 / 34.071 / 37.517 |
| CPU seconds | 1302.28 | 1855.56 |
| Peak sampled service tree RSS, bytes | 532135936 | 523698176 |
| Peak sampled worker RSS, bytes | 504397824 | 495493120 |
| Peak scratch, bytes | 320229376 | 309284864 |
| Peak spill, bytes | 32899072 | 61739008 |
| Peak allocated library, bytes | 739631104 | 722341888 |
| Steady library, bytes | 437096448 | 423489536 |

The original input and test process are outside the library. Only the
Linux charge includes the generator and client memory. Neither series
establishes performance on a different CPU, storage device or service.

## Native spill with an independent input digest

The [macOS records](spill-mac-4cfe54a.jsonl) cover the executable at
`4cfe54a` with the runner from `5902de0`. The combined test code SHA-256 is
`c846a2ce1bb8bf7d55c94c06e179bb822ed84dec438e07acf221eeb94855db49`.
All 31 private runs matched the 390,000,070-byte source hash and the
typed outputs from validation, filtering to 15,000 rows, aggregation into
100 groups and a complete external sort. The dense design was rejected
in every run. No scratch files remained.

| Step | Median (s) | p95 (s) | Maximum (s) |
| --- | ---: | ---: | ---: |
| Upload | 1.341 | 3.076 | 4.583 |
| Validate | 23.320 | 39.604 | 52.575 |
| Filter | 6.950 | 13.425 | 13.535 |
| Group | 2.261 | 4.301 | 7.330 |
| Sort | 18.126 | 28.541 | 35.053 |

After the warm-up, the 30 timed observations used 1,350.143 CPU seconds.
Maximum process-tree RSS was 385,957,888 bytes. Maximum observed worker
usage was 363,216,896 bytes. Scratch reached 320,237,568 bytes including
a spill peak of 33,062,912 bytes. The peak library allocation including
temporary data was 742,748,160 bytes and the largest steady addition was
439,816,192 bytes. These maxima need not occur in the same sample.

## Service replacement

See the [earlier](hosted-37d75d2.jsonl) and [revised](hosted-a365502.jsonl)
single-host rehearsals. The latter measured two replacements in 0.868 s
and 1.601 s and recovery after a deliberately incompatible schema in 1.797 s.
It exercised four queued requests, one active slot, 20 duplicates,
cancellation at 0.009 s and termination at 0.013 s. The cgroup peaked at
239,894,528 bytes. The saved backup was 126,753,198 bytes.
The three restored studies reproduced on the same image. This smaller
snapshot does not measure a 1 GiB recovery or a version transition.

## Two-build recovery on macOS

[This run](admin-a2c9c44.json) used the laptop profile. Eight synthetic
128 MiB CSV sources alone totalled 1 GiB. The three study examples and
the catalogue brought the verified backup payload to 1,097,667,636 bytes.
The library, snapshot and recovery directory were distinct private paths
on the same SSD. This measures local recovery, without the cost of copying
an encrypted backup to another location. No measurement from this drill
changes the 1 GiB saved limit on the small host.

Stop through backup and two full byte checks took 4.866 s, including a
separate Python read of each file. Update to readiness took 8.929 s from
shutdown. Reverting to the previous build and an independently verified
restored library took 6.100 s from the second shutdown. Both transitions
and all readbacks and replays took 42.056 s. The longest individual replay
was the assay during update at 16.021 s with concurrent workloads. The
script required no interaction after launch. Human review, independent
key storage, acquisition and manual operator time were not measured.

Use the test harness from `a2c9c44` for this original measurement. Supply
two independently verified executable paths with their sibling runtimes,
built at `a365502` and `a2c9c44` respectively. Allow at least
6 GiB free. The client uses disposable loopback libraries. It checks
11 immutable version identities and the three original result hashes,
replays all three studies on both builds and asserts that a withdrawal
after backup survives reversion using newer controls.

```sh
python3 -B tests/performance/admin.py "$old" "$new"
```

## Format 2 and one GiB of uploads

The [macOS arm64 drill](admin-6acc320.json) used the script from
`6acc320`, the earlier binary at `3f9a751` and its successor at `6acc320`.
Run the command above with those builds in that order. Allow room for the
original, the operator backup, the migration backup and the restored
library. This trial ran alongside other synthetic tests.

The old library held 1,097,901,536 saved bytes. Backup and two checks of
1,097,668,064 payload bytes took 6.257 s. The migration, including another
snapshot and verification, took 5.695 s. Readiness on the new binary took
16.723 s from stopping the old service. The previous binary reopened a
freshly restored library in 6.107 s from the second shutdown. All checks
and the two transitions took 56.557 s. Sampled peak service and worker RSS
during preparation was 336,478,208 bytes, scratch 151,027,712 and staging
134,217,728. These are separate peaks.

The test verified 11 input identities. It read the original receipts,
then repeated each study twice with the new binary. Only the changed
parser, preparation and calculation implementations and their environment
affected the comparison. The data, settings and result hashes matched.
The second replay matched the first computation on the new build. The old
binary restored the format 1 snapshot, honored the later withdrawal and
reproduced A, B and C. No hosted storage or external network was used.

The [repeat at ebdd9ac](admin-ebdd9ac.json) used the same prior binary after
changes to catalogue verification and snapshot staging. Backup with both
checks took 5.795 s, migration 5.135 s, update to readiness 15.534 s and
recovery to readiness 6.086 s. The 54.153 s for both transitions includes
A–C replays under both binaries. The eleven identities and the withdrawal
survived. Separate recorded peaks during preparation were 338,313,216 bytes
for service and worker RSS, 151,068,672 for scratch and 134,217,728 for
staging. Other synthetic tests were active. The script measures elapsed
time, leaving hands-on operator minutes unmeasured.

The [repeat at 53a901e](admin-53a901e.json) used the same earlier binary
and 1,073,741,824 bytes of synthetic uploads. Backup took 4.980 s, the
built-in check 1.022 s and the additional independent read 0.631 s.
Together with bookkeeping they took 6.637 s. The snapshot used
1,097,728,000 bytes. Migration took 7.794 s. The updated service was ready
in 16.103 s and the restored service in 7.554 s. The complete change and
reversal took 49.395 s, including replay. The original Factorial method
was retired. Local and imported replay of that version were refused by
the newer service. The test deliberately selected the revised solver,
checked the preserved result and repeated the calculation. On rollback
the original three studies replayed with matching hashes. All eleven
versions and the later withdrawal checked out. Sampled preparation peaks
were 334,430,208 bytes for the service tree, 151,027,712 for scratch and
134,217,728 for staging. This was one scripted trial on macOS arm64 under
concurrent test load.

## Historical mean and model receipts

The [965604e drill](admin-965604e.json) started from the same format 1
build and one GiB of uploads. The earlier library held 1,097,901,536
saved bytes. Backup with verification took 6.206 s. Migration took
6.208 s and the candidate became ready in 17.397 s after shutdown.
The [two retired contracts](disconnected.md#reviewing-changed-tests-during-replacement)
required explicit replacement for B and C. The check retained each old
receipt and verified the expected differences including the B estimate
hashes. After rollback in 8.594 s, all eleven identities, the withdrawal
and the original A–C replays matched. The entire update and rollback
drill with replays took 73.999 s. Sampled preparation peaks were
339,886,080 bytes of process tree RSS, 151,031,808 bytes of scratch
and 134,217,728 bytes of staging. Other synthetic tests ran concurrently.

## Coefficient labels during recovery

The first `8463f08` run stopped during the migrated Factorial check.
The earlier harness compared every estimate field for exact equality.
Comparing the two original fits separately identified three changed
[tail descriptions](../methods/factorial.md#verifying-underflow-during-an-upgrade).
Every numeric field and the diagnostic digest matched. The old result
must stay intact. A new fit must use the revised label on each of the
three coefficients. The revised harness rejects even a single representable
step in one logarithm.

The [repeat](admin-8463f08.json) used `3f9a751` and `8463f08` with the
`a0d0526` harness on macOS arm64. The 1 GiB of synthetic uploads took
43.268 s to prepare alongside the three example studies. The snapshot
occupied 1,097,728,000 bytes. Backup took 5.121 s, built-in verification
0.797 s and a separate read of every file 0.590 s. Together with other
bookkeeping the checks took 6.516 s. The new service reached readiness
in 13.782 s after shutdown. Migration took 5.833 s within this interval.
Restore to the previous service took 9.387 s. The complete change and
rollback with replay took 56.043 s. All eleven version identities,
the post-backup access withdrawal and all three original studies checked
out. During preparation sampled process tree RSS peaked at 330,235,904
bytes, scratch at 135,270,400 bytes and staging at 134,217,728 bytes.
These are elapsed times under concurrent test load. No human operator
time was measured.

## Update with the same numerical implementations

The [macOS arm64 drill](continuity-9e150b2.json) used the harness from
`3b6c331` and two builds with the same calculation code. The GitHub
checkout of `6529b00` was the earlier installation. The later executable
came from `9e150b2`. The database was already at format 2. No migration
was applied. The drill used the laptop profile on a 16 GiB M1 Pro, with
other tests running. The eight 128 MiB uploads were additional to the
three studies. A backup command, candidate verification and a separate
read of every object and the catalogue verified 1,097,714,456 bytes.

Both the transferred package and the local replay used new runs with
no result cache. In the new build, only the environment changed. After
rollback even that matched. All 27 hashes per study agreed with the
[earlier synthetic results](../../testdata/replay-8463f08), including
diagnostics. All eleven versions remained readable. A withdrawal between
backup and rollback was still in force. The provider connection remained
closed. Elapsed times in seconds include persistence and local checks.

| Interval | Seconds |
| --- | ---: |
| Prepare the library | 36.150 |
| Drain through backup and both checks | 5.864 |
| Drain through updated readiness, including backup | 8.699 |
| Rollback through restored readiness | 6.576 |
| Full update and rollback, including all replay checks | 41.807 |

The service, its workers and the administration commands used 67.797
CPU seconds across the drill. During preparation the sampled RSS reached 331,022,336 bytes, scratch
135,143,424 bytes and staging 134,217,728 bytes. The complete index and
[offline checker](../../tests/maintenance/evidence.py) keep the two
replay timings separate. A transfer includes export and an independent
numerical check. No time was measured for off-site storage or human
intervention.

```sh
python3 -B tests/performance/admin.py --same-methods "$old" "$new"
python3 -IB tests/maintenance/evidence.py
```

## Recovering earlier regression studies

The [administration trial](admin-796909d.json) moved a format 1 library
from `559e6dc` to `796909d` and restored it to the earlier service.
The [test](../../tests/performance/admin.py) ran from `3a5bcb2` on a
16 GiB M1 Pro, with other tests active. Eight 128 MiB synthetic uploads
and the three example studies used the laptop profile. The separate
read of every object and the catalogue verified 1,097,668,064 bytes.
The snapshot occupied 1,097,728,000 bytes.

| Interval | Elapsed seconds |
| --- | ---: |
| Prepare and check original sources | 37.358 |
| Backup, verification and independent read through completion | 5.536 |
| Migration alone | 6.643 |
| Stop through update readiness, including backup | 13.513 |
| Revert through earlier service readiness | 7.006 |
| Full update and rollback with replay | 46.071 |

The intervals overlap. CPU usage was 70.861 seconds. During preparation
the sampled process tree reached 337,821,696 bytes of RSS. Scratch reached
151,068,672 bytes and staging 134,217,728 bytes. The trial checked all
eleven version identities and preserved a withdrawal made after backup.
Both obsolete methods refused replay during the update. The test explicitly
selected new versions for Assay and Factorial and checked their results.
After rollback the earlier service reproduced all three original studies.
Human review and operator time remain unmeasured.

## A warm-up below the pressure threshold

In [the next Linux arm64 series](reclaim-linux-4a08381.jsonl) at
`4a08381`, the first of 31 launches did not exercise the earlier reclaim
threshold. Its child cgroup peaked at 642,613,248 bytes. The parent
counter for `memory.high` stayed at zero. **The series failed** its
requirement for a positive increase at each launch. All 30 timed trials
increased that counter. It reached 16,237. The highest child charge
across the 31 runs was 959,651,840 bytes. There were no recorded
hard-limit or out-of-memory events. These measurements include the
client and generator. The guest had no swap and used direct I/O for its
dedicated 6 GiB loop volume. Other work was active on the host.

All 31 studies produced the expected source and typed results, refused
the dense fit and cleaned up. The image was
`6056f354fb6a80d45fadf529f5d6cfab7545735e3d68a24b050f7cff94b786b4`.
Use `python3 -B tests/performance/guards.py` to check the failed record.
The test also inserts a second missing increase and a discontinuity
after zero. The reporter now checks the study outputs and the complete
counter sequence before identifying the trials without an event.
The earlier success on `96218f9` remains a separate observation.

## Native spill with the diagnostic overview

The [macOS arm64 series](spill-mac-4a08381.jsonl) at `4a08381` used
the 16 GiB M1 Pro with other tests active. One warm-up and 30 timed
launches each used a new library and processed 1.5 million rows.
Executable SHA-256
`b4517617d94a719450e3becce58a1af470911243d94137b16452cbd29a4c094e`.
All source, result, rejection and cleanup checks passed. Minimum
starting free space was 6,200,184,832 bytes. There was no cgroup cap.
The [separate guest run](#a-warm-up-below-the-pressure-threshold)
failed its pressure check.

| Stage | Median s | p95 s | Maximum s |
| --- | ---: | ---: | ---: |
| Upload | 4.319 | 6.101 | 12.740 |
| Validate | 24.200 | 32.350 | 34.620 |
| Filter | 6.088 | 6.784 | 6.930 |
| Group | 1.957 | 2.587 | 4.453 |
| Sort | 20.303 | 24.855 | 25.054 |

CPU across the timed trials totalled 1,380.640 seconds. Including the
warm-up, service and worker RSS reached 555,139,072 bytes together.
Worker RSS reached 525,991,936 bytes. Scratch peaked at 319,696,896
bytes, including up to 31,948,800 bytes of spill. Library allocation
reached 739,102,720 bytes and steady storage 436,211,712 bytes.

## Repeat after the quiet warm-up

At `3938a6b` all [31 fresh launches](spill-linux-3938a6b.jsonl)
increased the pressure counter. The same parent started at 16,237
and reached 35,991. The warm-up added 489 events. The series added
19,754 in total, with zero hard-limit and out-of-memory events.
The [previous failure](#a-warm-up-below-the-pressure-threshold)
is a separate series. Earlier reclaim remains material to this result.

Each child consumed up to two CPUs with a 1 GiB memory limit and an
896 MiB `memory.high` threshold on its dedicated parent. Docker warned
that the guest lacked swap accounting. The guest had no swap devices.
The disconnected arm64 guest used direct I/O to the same 6 GiB
disposable volume. The macOS host ran other tests concurrently.
Image SHA-256 was
`a8dcacca4a5528b28261d15b8a86685065b670109d44b5d075a591db4674bbe3`.
The [harness](../../tests/performance/spill_series.py) and executable
share the revision. Each record includes the two distinct file digests.

All sources had 1.5 million rows and 390,000,070 bytes. Every trial
matched the expected grouping, sort, counts and typed hashes, refused
the dense fit before allocation, spilled to disk and cleaned up. Times
in seconds exclude the one warm-up. The 30 measured trials consumed
1,625.733 CPU-seconds in total.

| Stage | Median | p95 | Maximum |
| --- | ---: | ---: | ---: |
| Upload | 1.343 | 3.108 | 3.922 |
| Validate | 22.912 | 26.383 | 30.644 |
| Filter | 8.155 | 8.860 | 9.354 |
| Group | 2.547 | 3.068 | 3.154 |
| Sort | 18.072 | 21.470 | 22.897 |

Peaks include warm-up. The largest cgroup charge, including generator,
client, file cache, workers and service, was **968,830,976 bytes**.
Peak sampled process-tree RSS was 518,311,936 bytes. Sampled worker
RSS reached 486,346,752 bytes. Scratch reached 309,284,864 bytes
including up to 60,526,592 spill bytes. Staging peaked at 390,004,736
bytes, steady storage at 423,489,536 bytes and total allocated storage
at 722,345,984 bytes. These peaks need not be simultaneous.

## Startup with execution reporting

At `3f331f1caa0b0aee4c0157413206577b4d13d608` the
[disconnected guest](disconnected.md#recovery-with-two-recorded-execution-environments)
used a fresh library for each launch, one CPU, 1 GiB total memory and
a dedicated ext4 volume. The native macOS application ran over loopback
on the 16 GiB M1 Pro, with host networking available and other tests
running. Power settings and filesystem caches were left unchanged.
Readiness included a successful probe. The twentieth service on each
platform stayed idle for five minutes.

| Measurement | [Linux arm64](cold-3f331f1.jsonl) | [macOS arm64](cold-mac-3f331f1.jsonl) |
| --- | ---: | ---: |
| Readiness median / p95 / maximum, s | 0.656 / 0.810 / 0.870 | 0.527 / 0.614 / 1.041 |
| Maximum empty library bytes | 110,592 | 102,400 |
| Total CPU s including idle | 10.489 | 10.710 |
| Idle s | 300.005 | 300.915 |
| Idle CPU s | 0.13153 | 0.08130 |
| Idle % of one CPU | 0.0438 | 0.0270 |
| Final RSS bytes | 34,656,256 | 17,612,800 |

The Linux cgroup peaked at 51,658,752 bytes and ended at 26,275,840.
Resident file pages and shared pages make process RSS and memory
charged to the cgroup different measures. Only the coordinator was
present at both Linux idle checks. The Mac sampler saw no workers
in 301 readings and a peak idle RSS of 31,703,040 bytes. Process
high water reached 63,864,832 bytes over all launches. The native
executable SHA-256 was
`7c772712de69324b2618c837edcb45d89f00419ec0f8720b9d9141f2cae0e3a3`.
Recalculate with `python3 -B tests/performance/report.py docs/evidence/cold*-3f331f1.jsonl`.

## Replacement with one GiB and independent execution checksums

Two offline drills on a 16 GiB M1 Pro installed `c54528e` during a
maintenance window and then restored the earlier installation. Both used
new laptop libraries and loopback. Other tests ran concurrently. Eight
128 MiB uploads accompanied Motion, Assay and Factorial. The client
read every catalogue and object byte again and checked each checksum
independently. In both cases 11 version identities, limits and an access
withdrawal survived rollback. The tests did not time a human operator.

| Interval or resource | [Migration from 559e6dc](admin-c54528e.json) | [Replacement of 3f331f1](continuity-c54528e.json) |
| --- | ---: | ---: |
| Prepare sources, s | 53.935 | 36.142 |
| Backup including both checks, s | 4.261 | 4.354 |
| Stop through updated readiness, s | 10.147 | 6.552 |
| Revert through earlier readiness, s | 6.375 | 5.960 |
| Total update and rollback with replays, s | 43.983 | 39.454 |
| CPU s including preparation | 75.920 | 67.906 |
| Verified bytes | 1,097,668,064 | 1,097,714,456 |
| Allocated backup bytes | 1,097,728,000 | 1,097,785,344 |
| Preparation peak process tree RSS bytes | 332,447,744 | 336,560,128 |
| Preparation peak scratch bytes | 134,942,720 | 135,241,728 |

The readiness intervals include work also counted in the total. The first
trial ran the [administration client](../../tests/performance/admin.py)
from `6fb1db2` with a format 1 library. Migration took 4.419 s. The
service declined direct replay of both obsolete methods. Explicit
replacements used the updated Welch and linear methods. After rollback
the old service reproduced the original calculations.

The second trial used the client at `ce3881c` with format 2 throughout.
The [layer check](../../tests/performance/study_identity.py) keeps the
archived Apple silicon values and reconstructs the current method, recipe
and preparation bindings. All 27 digests per study matched, both on
local replay and replay from an export. The client changed only the
build ID and executable SHA-256 in a copy of the original environment
bytes. The expected hash after updating was
`5a73c3bfbeed0f9a7d5b8ca7f5157749080bbcb13403d56b0ba46401ec80cd4a`.
Both routes reported this digest after the original one and returned
the exact predicted bytes. After rollback the entire environment matched
again. The [offline audit](../../tests/maintenance/evidence.py) rejected
17 changes to the record.

Point `old` and `new` to separate verified native executables. Use the
first command for the format 1 study and the second for the two builds
with identical methods. Each invocation needs at least 6 GiB free.

```sh
python3 -B tests/performance/admin.py "$old" "$new"
python3 -B tests/performance/admin.py --same-methods "$old" "$new"
python3 -IB tests/maintenance/evidence.py
```

## Repeated studies with execution reporting

The [Linux](run-linux-3f331f1.jsonl) and [macOS](run-mac-3f331f1.jsonl)
observations at `3f331f1caa0b0aee4c0157413206577b4d13d608` include
a recorded warm-up and 30 timed trials per workload and host. Every run
used a new directory. All 372 finished and passed the timing and capacity
checks on these systems. The 186 Motion, Assay and Factorial hashes matched
the corresponding [transfer](exchange.md#independent-checks). On each
platform the two widths of Factorial gave the same numerical core.

| Condition | Small profile | Laptop profile |
| --- | --- | --- |
| Machine | Disconnected Linux arm64 guest with one CPU and 1 GiB per service, no swap | Native 16 GiB M1 Pro, loopback, network available on host |
| Docker image or native executable SHA-256 | `5563ec9cba77c0f7bd4aab3eea6f4ac84a37ff6e7e66111702356dffeae59ee1` | `7c772712de69324b2618c837edcb45d89f00419ec0f8720b9d9141f2cae0e3a3` |
| Minimum free bytes observed | 3,168,825,344 | 19,924,738,048 |
| Highest readiness p95 | 1.471 s | 1.038 s |
| Service cgroup maximum including workers | 276,201,472 bytes | Unavailable |
| Highest observed share of a worker reservation | 71.61% | 72.85% |

Reservations in the last row were 320 MiB for the near-limit input.
Both Factorial widths used at most 20.63% and 23.66% respectively of
their 704 MiB worker budgets. These fractions include warm-ups. They
describe these inputs only. Other checks ran concurrently. Host power
and filesystem cache settings were unchanged.

Answer, fit and round trip give median / nearest-rank p95 seconds. Answer
includes import through fit. Fit includes preview. Round trip includes
export and fresh replay. CPU sums the 30 timed journeys in seconds.
The remaining columns show maxima in MiB across all 31 observations.
For individual times, unrounded sizes and trial order, see the files
above. Recompute with `python3 -B tests/performance/report.py docs/evidence/run-*-3f331f1.jsonl`.

| Profile | Study | Answer | Fit | Round trip | CPU | RSS | Worker | Cgroup | Steady | Scratch |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | A | 0.070 / 0.121 | 0.032 / 0.066 | 0.057 / 0.085 | 24.16 | 99.95 | 68.82 | 49.63 | 0.02 | 0.00 |
| small | B | 2.832 / 3.756 | 2.193 / 2.886 | 2.415 / 3.693 | 179.70 | 136.75 | 107.29 | 97.57 | 0.04 | 0.02 |
| small | legacy | 1.385 / 1.757 | 1.032 / 1.187 | 1.083 / 1.387 | 91.43 | 171.27 | 149.73 | 190.81 | 18.53 | 8.15 |
| small | near-limit | 2.064 / 2.978 | 1.483 / 1.890 | 1.594 / 2.122 | 131.37 | 261.48 | 229.14 | 263.41 | 24.24 | 8.15 |
| small | C | 5.046 / 5.992 | 4.073 / 4.914 | 4.915 / 6.120 | 325.85 | 175.58 | 145.07 | 174.30 | 39.90 | 21.83 |
| small | C64 | 6.941 / 9.253 | 4.212 / 5.559 | 6.751 / 10.420 | 446.65 | 176.23 | 145.20 | 191.41 | 53.83 | 33.29 |
| laptop | A | 0.138 / 0.252 | 0.075 / 0.112 | 0.088 / 0.129 | 21.73 | 54.42 | 23.03 | — | 0.03 | 0.00 |
| laptop | B | 3.130 / 3.955 | 2.335 / 2.864 | 2.572 / 3.013 | 186.63 | 155.61 | 125.77 | — | 0.09 | 0.02 |
| laptop | legacy | 1.311 / 1.541 | 0.974 / 1.109 | 0.989 / 1.229 | 84.40 | 219.70 | 188.80 | — | 18.57 | 8.15 |
| laptop | near-limit | 2.050 / 2.290 | 1.456 / 1.644 | 1.493 / 1.847 | 122.37 | 262.81 | 233.11 | — | 24.28 | 8.94 |
| laptop | C | 4.341 / 6.165 | 3.450 / 4.861 | 4.160 / 5.517 | 277.70 | 195.14 | 163.34 | — | 39.77 | 22.38 |
| laptop | C64 | 6.169 / 8.104 | 3.577 / 4.595 | 5.806 / 6.971 | 378.72 | 196.16 | 166.50 | — | 53.69 | 34.24 |

## Checking one GiB after the reservation change

Two local Apple silicon trials used the laptop profile, the
[administration client](../../tests/performance/admin.py) at
`4ed61ad` and 1,073,741,824 original bytes per library. Use the
[commands for separate executables](#replacement-with-one-gib-and-independent-execution-checksums)
with the earlier and updated builds below. An incomplete test directory
without its runtime refused to start. The migration below used the
complete prior installation with the same executable checksum.

| Interval or resource | [Migration from 559e6dc](admin-4ed61ad.json) | [Replacement of aa1fcf7](continuity-4ed61ad.json) |
| --- | ---: | ---: |
| Source preparation, s | 34.119 | 36.319 |
| Backup including verification and independent read, s | 4.121 | 4.280 |
| Update to ready, s | 9.376 | 6.509 |
| Rollback to ready, s | 4.893 | 5.224 |
| Update and rollback including replays, s | 38.552 | 37.957 |
| CPU s including preparation | 66.977 | 66.431 |
| Verified bytes | 1,097,668,064 | 1,097,714,456 |
| Allocated backup bytes | 1,097,728,000 | 1,097,785,344 |
| Preparation peak process tree RSS bytes | 338,067,456 | 337,166,336 |
| Preparation peak scratch bytes | 135,147,520 | 151,031,808 |

Both trials verified 11 versions and kept the withdrawal after rollback.
The first applied the schema migration in 3.847 s, required explicit
replacements of two earlier methods and recovered all three original
calculations. The second kept the same schema and methods. The comparison
verified all 27 measurement digests per study after updating and after
rollback, through both local and export replay.

Before the same-method test we took the macOS environment from the
[reciprocal exports](exchange.md#replaying-in-both-directions) and
changed only the build and executable identities. The predicted prior
checksum was `8989ed0ad5641dc5258958859d2dcfc3121494d124119cbdab990c58e4899750`.
The update restored `4fb5ad9fbca0ee1efd24982abd543c7bf874dcab9dae0d73a05e3877fca6d56f`.
The audit checked both binaries and rejected 21 modified records.
The measurements overlap, include concurrent system activity and
exclude operator time. They cover this fixture size and hardware only.

## One GiB with block checks

Two Apple silicon trials used the [same procedure](#replacement-with-one-gib-and-independent-execution-checksums)
at `aa13a37` after the [space and destination changes](reserve.md).
Each used the laptop profile, 1,073,741,824 input bytes, 11 versions
and a withdrawal after the snapshot. Concurrent checks were active.
This measures the commands and replays, excluding operator time.

| Measurement | [From format 1, 559e6dc](admin-aa13a37.json) | [Same methods, 4ed61ad](continuity-aa13a37.json) |
| --- | ---: | ---: |
| Preparation, s | 36.055 | 36.738 |
| Backup with verification and independent read, s | 4.479 | 4.840 |
| Update until ready, s | 10.678 | 7.350 |
| Rollback until ready, s | 5.813 | 6.198 |
| Update through rollback with replay, s | 42.222 | 56.093 |
| CPU with preparation, s | 70.703 | 70.513 |
| Verified snapshot bytes | 1,097,668,064 | 1,097,714,456 |
| Allocated snapshot bytes | 1,097,728,000 | 1,097,785,344 |
| Preparation process tree peak RSS, bytes | 335,577,088 | 329,580,544 |
| Preparation peak scratch, bytes | 135,438,336 | 135,270,400 |

Migration took 4.675 s. Assay and Factorial on the new format required
explicit replacement after implementation changes. The reverse path
reopened all three studies with the prior software and retained the
withdrawal. In the same-method test, all 81 study hashes matched through
local and export replay. Starting with the earlier [macOS environment](exchange.md#replaying-in-both-directions)
and substituting only the new build and executable hashes gave the
predicted environment SHA-256 `a2a6bd9e757629f0c0683c8dc4632dc7a001af0135fa1ef3540926d28afabc79`.
The [offline checker](../../tests/maintenance/evidence.py) compares
both identities and refuses 21 altered continuity records.

## Ten million records with active maintenance checks

At `a14a4dd`, [three independent launches](spill-large-mac-a14a4dd.jsonl)
processed 10,000,000 rows and 40 numeric columns. Each source occupied
5,200,000,150 bytes. The service used the large profile on the 16 GiB
M1 Pro with other builds and tests in progress. Initial free space
ranged from 49,996,709,888 to 50,520,502,272 bytes. Executable SHA-256
`cb74a3d238ca39f720497a5e77bf2b626dd1c8b3963f6148c4341da6d5036b44`.
The worker sandbox denied outbound connections. These native launches
had no cgroup limit or host-wide egress block.

All stages met the 540 s target. The dense model stopped before allocation
with `DESIGN_LIMIT`. The filter kept 100,000 records. All 100 group sums
and the external sort agreed with the independent checksums, and all
three scratch checks passed. The following times are in seconds.

| Trial | Upload | Validate | Design refusal | Filter | Group | Sort | CPU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 10.406 | 207.300 | 0.619 | 55.200 | 11.760 | 160.053 | 419.676 |
| 2 | 9.830 | 212.331 | 0.658 | 57.619 | 12.242 | 164.049 | 425.519 |
| 3 | 11.560 | 205.990 | 0.638 | 55.690 | 12.015 | 163.777 | 423.082 |

Memory and allocated storage are in bytes. The service RSS includes
workers and scratch includes spill. Peak samples need not coincide.
The generated source file outside the library is extra.

| Trial | Service RSS | Worker RSS | Scratch | Spill | Staging | Library peak | Steady |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1,129,414,656 | 1,100,922,880 | 3,893,633,024 | 1,049,133,056 | 5,203,361,792 | 9,461,743,616 | 5,634,961,408 |
| 2 | 1,154,449,408 | 1,127,251,968 | 3,893,899,264 | 1,073,414,144 | 5,184,184,320 | 9,459,175,424 | 5,632,561,152 |
| 3 | 1,174,454,272 | 1,146,994,688 | 3,893,370,880 | 1,065,451,520 | 5,209,341,952 | 9,468,313,600 | 5,640,941,568 |

Recompute the frozen digests and the three-trial report separately.
Use the [capture procedure](#capture-a-new-spill-series) for a new run.
The four-core x86-64 workstation with an 8 GiB service cap still needs
its own measurements.

```sh
python3 -B tests/science/spill_bytes.py --large | cmp - testdata/spill-bytes-large.json
python3 -B tests/science/spill_reference.py --large | cmp - testdata/spill-large.json
python3 -B tests/performance/report.py docs/evidence/spill-large-mac-a14a4dd.jsonl
```

## Laptop sort after the reader update

The [31 native launches](spill-mac-2223e1e.jsonl) used
`2223e1e68e4f31485d070b44830fa98feedb4140` on the 16 GiB M1 Pro while
other tests ran. Each new library received 390,000,070 bytes, 1.5 million
rows and 20 columns. Free space before each trial was at least
48,063,606,784 bytes. The executable SHA-256 was
`70530ec3e4200bb92d8533577b1b8e2ae0288bb6fa8ce60d753f6df92600c8b8`.
The first launch is the warm-up. Times in seconds cover the next 30.

| Stage | Median | p95 | Maximum |
| --- | ---: | ---: | ---: |
| Upload | 0.548 | 0.943 | 0.957 |
| Validate | 18.501 | 19.908 | 20.837 |
| Filter | 5.814 | 6.161 | 6.244 |
| Group | 1.951 | 2.018 | 2.030 |
| Sort | 14.435 | 16.315 | 17.245 |

All 31 dense fits stopped before allocation in under 0.309 s each.
The source, filtered records, 100 group sums and sorted table matched
the independent digests. Scratch cleanup passed after every launch.

The timed runs used 1,225.228 CPU seconds. Across all 31 trials, the
service and workers together reached 569,311,232 bytes RSS. Workers
reached 535,216,128 bytes. Scratch peaked at 320,020,480 bytes,
including up to 33,521,664 bytes of spill. Library allocation peaked
at 727,027,712 bytes and steady storage at 423,534,592 bytes.
These measurements used native worker isolation without a cgroup.

```sh
python3 -B tests/performance/report.py docs/evidence/spill-mac-2223e1e.jsonl
```

## One GiB across a change to the reader

The [Apple silicon measurement](upgrade-6b939a1.json) covers a local
update from `ba396c77571297cdbe33b1dfb0bee87b22c7e379` to
`6b939a1c30a74189d03590ba34ca4bcf08934467` and a rollback
to the earlier executable with its own snapshot. Both builds use
format 2. A separate [migration](#one-gib-with-block-checks) uses a
format 1 library. The [administration client](../../tests/performance/admin.py)
at `403342a` used the laptop profile, eight 128 MiB uploads, and
the three synthetic studies. Other tests were active on this 16 GiB
M1 Pro. These timings exclude human review.

| Phase | Seconds |
| --- | ---: |
| Prepare studies and 1 GiB of additional records | 36.912 |
| Write snapshot | 3.348 |
| Verify snapshot with new executable | 0.808 |
| Rehash every saved file independently | 0.586 |
| Stop through completed backup checks | 4.751 |
| Check for migrations | 0.767 |
| Stop through update readiness | 7.098 |
| Stop through rollback readiness | 6.078 |
| Entire update through rollback including replay | 40.393 |
| CPU including preparation | 69.200 |

Several phases overlap in this table. The initial free space was
41,710,510,080 bytes. The snapshot contained 1,097,714,456 verified
payload bytes and occupied 1,097,785,344 bytes on disk.
During preparation the sampled peaks were 337,444,864 bytes of RSS
including workers, 303,398,912 bytes of worker RSS and 151,068,672
bytes in scratch. The trial checked 11 versions and kept a subsequent
withdrawal in force after rollback.

The update retained 27 of 27 Motion hashes, 24 Assay hashes and 25
Factorial hashes. The [verification program](../../tests/performance/admin_records.py)
derives the expected changes from the two sets of reader, preparation
and analysis fingerprints. A second replay of each updated study
matched exactly. The restored version of each study also reproduced
the original 27 digests via local and file replay. The tests reject
26 damaged reports. They preserve the distinction between a change
to how a result was calculated and a change to its value.

To repeat, set `old` and `new` to the absolute paths of the two
verified executables on Apple silicon. Use a private temporary
directory with at least 6 GiB free. The two command options for
identical implementations and for changed implementations are
mutually exclusive.

```sh
python3 -B tests/performance/admin.py --same-recipes "$old" "$new"
python3 -IB tests/maintenance/evidence.py
```

## Clean starts and idle cost on arm64

We ran `6b939a1c30a74189d03590ba34ca4bcf08934467` from two clean build
outputs. The [small Linux service](cold-6b939a1.jsonl) ran in Docker on
dedicated ext4, with no NIC in the guest, no swap, one CPU and 1 GiB total
memory. The image ID was `f448e330f0d6f58ec1b5ff4b06a1e333352027609a79a8137451a2bdf0e00311`.
The [native laptop](cold-mac-6b939a1.jsonl) executable was
`3563dea8d645ee98ae04d58bc77ca8ee42a6e1b09a2db43ec69eaeda6bdbc3a3`.
We used loopback and local-only settings on macOS. Both ran on the same
16 GiB M1 Pro alongside other tests, without clearing filesystem caches.
Each system started 20 fresh libraries. Readiness includes the worker
probe. The last process stayed available for five idle minutes.

| Measurement | Small Linux arm64 | macOS arm64 |
| --- | ---: | ---: |
| Readiness median / p95 / maximum in seconds | 0.612 / 0.678 / 0.709 | 0.548 / 0.575 / 0.919 |
| Largest empty library in bytes | 110,592 | 102,400 |
| Total CPU seconds including idle | 10.045 | 10.984 |
| Idle seconds | 300.006 | 300.623 |
| Idle CPU seconds | 0.10800 | 0.09301 |
| Idle share of one CPU | 0.0360% | 0.0309% |
| Final RSS in bytes | 27,713,536 | 12,566,528 |

Linux charged a maximum of 53,399,552 bytes to a service cgroup across
the launches. The last one ended at 19,058,688 bytes. Only the coordinator
remained at both Linux idle checks and at all 300 macOS idle samples.
The largest idle RSS on macOS was 32,194,560 bytes. The highest native
process reading over all launches was 63,897,600 bytes.

## Fresh libraries at both widths

At the same revision we ran each study in 31 new libraries per system.
Both the [small Linux](run-linux-6b939a1.jsonl) and
[native laptop](run-mac-6b939a1.jsonl) results include the warm-up and
30 timed trials. All 372 journeys completed with zero reported errors
or threshold crossings. Readiness p95 was at most 0.898 s on Linux
and 0.794 s on macOS. Minimum observed free space was 3,166,412,800
and 41,834,770,432 bytes respectively. The near-limit case reached
69.78% and 73.40% of its 320 MiB worker reservations. Both Factorial
widths stayed below 20.94% and 23.41% of their 704 MiB reservations.
These measurements cover these inputs and machines only.

Times show the median and nearest-rank p95 in seconds, excluding warm-up.
Answer spans import through fit, fit includes preview, and round trip
includes export and fresh replay. CPU sums the timed trials in seconds.
The last five columns show maxima in MiB, including warm-up. RSS sums
processes with shared pages. The Linux cgroup includes file cache and
counts shared pages differently. The overall cgroup peak was 274,890,752
bytes during the near-limit case.

| Profile | Study | Answer | Fit | Round trip | CPU | RSS | Worker | Cgroup | Steady | Scratch |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| small | A | 0.068 / 0.111 | 0.032 / 0.047 | 0.057 / 0.081 | 20.14 | 101.13 | 71.45 | 51.08 | 0.02 | 0.00 |
| small | B | 2.761 / 2.933 | 2.131 / 2.316 | 2.355 / 2.534 | 168.34 | 138.24 | 109.04 | 96.65 | 0.04 | 0.02 |
| small | legacy | 1.369 / 1.700 | 1.023 / 1.361 | 1.040 / 1.222 | 87.82 | 184.05 | 154.09 | 194.41 | 18.53 | 8.15 |
| small | near-limit | 2.071 / 2.474 | 1.476 / 1.689 | 1.549 / 1.949 | 124.72 | 257.23 | 223.27 | 262.16 | 24.24 | 8.15 |
| small | C | 5.031 / 5.239 | 4.015 / 4.227 | 4.712 / 5.071 | 306.89 | 176.36 | 147.36 | 174.79 | 39.90 | 21.83 |
| small | C64 | 6.651 / 7.271 | 3.949 / 4.399 | 6.513 / 7.096 | 414.18 | 179.04 | 146.39 | 192.00 | 53.83 | 33.29 |
| laptop | A | 0.127 / 0.164 | 0.071 / 0.086 | 0.088 / 0.114 | 21.01 | 55.23 | 23.02 | — | 0.03 | 0.00 |
| laptop | B | 2.984 / 3.093 | 2.224 / 2.351 | 2.439 / 2.691 | 180.88 | 156.94 | 124.91 | — | 0.09 | 0.02 |
| laptop | legacy | 1.328 / 1.427 | 0.993 / 1.106 | 0.996 / 1.118 | 83.46 | 220.38 | 187.58 | — | 18.57 | 8.15 |
| laptop | near-limit | 2.054 / 2.173 | 1.457 / 1.510 | 1.489 / 1.733 | 121.01 | 268.86 | 234.89 | — | 24.28 | 8.88 |
| laptop | C | 4.361 / 4.736 | 3.455 / 3.553 | 4.023 / 4.304 | 270.74 | 196.00 | 164.22 | — | 39.77 | 21.74 |
| laptop | C64 | 6.064 / 6.535 | 3.471 / 3.815 | 5.718 / 6.163 | 370.83 | 196.53 | 164.75 | — | 53.69 | 34.09 |

On Linux, the p95 times to freeze C and C64 were 1.096 and 2.917 s.
Replay took 5.007 and 6.937 s. On macOS, freeze took 1.023 and
2.839 s and replay took 4.232 and 6.073 s. Worker peaks on Linux
include the kernel high-water readings. The Mac sampler may miss
a brief peak. See the [build checks](rebuild.md) for the same source.

```sh
python3 -B tests/performance/report.py docs/evidence/run-*-6b939a1.jsonl docs/evidence/cold*-6b939a1.jsonl
python3 -B tests/performance/guards.py
```

## Spill on a dedicated virtual disk

The [31 Linux observations](spill-raw-linux-6b939a1.jsonl) at
`6b939a1c30a74189d03590ba34ca4bcf08934467` used the laptop profile. The
disconnected Linux arm64 guest had three virtual CPUs, 4 GiB of memory
and no swap. Each trial put the generator, client, coordinator and
workers in one new Docker container with two CPUs and a 1 GiB hard
memory limit. We used ext4 directly on a virtual block device, with
no loop mount or custom reclaim threshold. The host was a 16 GiB M1
Pro with low power mode off. Other tests ran concurrently and filesystem
caches could be warm. Free space before each trial was at least
10,291,335,168 bytes.

Image ID `f448e330f0d6f58ec1b5ff4b06a1e333352027609a79a8137451a2bdf0e00311`.
The [timing script](../../tests/performance/spill_series.py) at that
revision used a fresh private directory for each import of 1,500,000
records with 20 fields. The query buffer was 192 MiB. The first trial
was the warm-up. Time in seconds for the next 30 was as follows.

| Stage | Median | p95 | Maximum |
| --- | ---: | ---: | ---: |
| Upload | 0.504 | 1.140 | 1.212 |
| Validate | 19.426 | 20.322 | 21.482 |
| Filter | 7.191 | 7.748 | 7.773 |
| Group | 2.278 | 2.450 | 3.121 |
| Sort | 15.197 | 16.301 | 17.434 |

Across all 31 launches the slowest stage took 21.577 s and each dense
design refusal took less than 0.257 s. The source, validation, selection,
100 group totals and sorted table matched independent digests. The
scratch directories emptied after each trial. The timed trials used
1,373.280 CPU seconds after source generation. Service and worker RSS
together reached 523,714,560 bytes. Peak worker RSS was 494,809,088
bytes. The library used at most 722,341,888 bytes during processing
and 423,485,440 bytes at rest. Scratch reached 309,280,768 bytes,
including up to 64,196,608 spill bytes.

In 29 trials the cgroup high-water mark first reached exactly
1,073,741,824 bytes at the sort check. The kernel recorded 16,138
`max` events and no OOM events or kills across the 31 containers.
The Docker engine warned that separate swap limits were unavailable.
The guest had no active swap devices. This result has **no measured
memory headroom** and does not clear the earlier [buffered loop
failure](#buffered-loop-storage-after-windowed-writes).
Recompute with `python3 -B tests/performance/report.py docs/evidence/spill-raw-linux-6b939a1.jsonl`.

### Check the container's actual limits

We repeated a **single smoke trial** with the same image and the
reader at `368aaf398d9efa18bbb2fe6f374d48e1ec56cdcc`. The disposable
volume had less than 33 GiB free. The large profile stopped at the
disk check before source generation. The laptop case measured a
200,000 µs quota per 100,000 µs period with three CPUs in its affinity
mask. Its private control group reported a 1,073,741,824-byte limit
and a 918,806,528-byte peak. The source and result digests matched
the full run. The timing reader refused this one row as a complete
series. For a repeat, use `--smoke` with the
[container command](#capture-a-new-spill-series) and check
`cpuQuota`, `cpuPeriod`, `affinity` and `limit` at every stage.
A four-core, 16 GiB x86-64 system is still needed for the large
profile under its full 8 GiB application limit.

## Apple silicon startup with distribution comparisons

The [20 launches at b522595](cold-mac-b522595.jsonl) used an Apple M1
Pro with 16 GiB of RAM, APFS and macOS 26.0.1. Low power mode was off.
Other checks, including the large spill series, ran concurrently. Each
launch used a new laptop library. Filesystem caches could be warm.
Minimum free space before launch was 29,924,249,600 bytes. The
executable SHA-256 was
`eaab808afccd6e1304802e76d901d93d7d6e8c2dee4f18fab60468a612385aa7`.

| Measure | Observation |
| --- | ---: |
| Readiness median / p95 / maximum, seconds | 0.536469 / 0.556004 / 0.569719 |
| Largest empty library, allocated bytes | 102,400 |
| Maximum sampled launch RSS, bytes | 32,210,944 |
| Maximum process high-water RSS, bytes | 63,946,752 |
| CPU for all launches including idle, seconds | 10.720653 |
| Failed launches / exceeded limits | 0 / 0 |

After the twentieth start, 300 samples over 300.649 seconds found
no worker processes. Idle CPU used 0.100849 seconds, 0.03354% of a
core. Service RSS peaked at 32,129,024 bytes in this interval and ended
at 9,191,424 bytes.

The client used loopback with providers off. Normal worker isolation
passed the executable probe. The physical host had network access.
A separate attempt to apply a second network sandbox to the entire
process tree stopped at the probe with `exact isolation unavailable`.
No data were submitted under that configuration. Keep that refusal.
For network isolation at the machine boundary see the
[disconnected guest](disconnected.md).

```sh
python3 -B tests/performance/native_cold.py ./litecompute > cold.jsonl
python3 -B tests/performance/report.py cold.jsonl
```

## Apple silicon startup after the comparison fix

The [20 native starts](cold-mac-d0c93c5.jsonl) used
`d0c93c527de9ea90d5c073462efa43cab2d60363` and executable SHA-256
`5278959a32f1a8ce2227042c29a9fc0c0f8b77710890e50d9079d09482954533`.
The same 16 GiB M1 Pro and SSD ran other synthetic trials, including a
10-million-row table. Low power mode was off, disk caches could be warm
and every library was new. At least 29,188,030,464 bytes were free before
each launch. The owner service used loopback, providers were off and
the worker isolation probe passed. The host had network access.

Readiness took 0.539337 s at the median, 0.580603 s at p95 and at most
0.601183 s. No start failed. Empty libraries occupied at most 102,400
allocated bytes. The largest launch RSS sample was 32,489,472 bytes.
Process high-water RSS reached 64,061,440 bytes. CPU totalled 10.694926 s
including the last idle period.

Over 300.628 s of idle time the sampler saw no workers in 300 checks.
The service used 0.090677 CPU s, 0.03016% of one core. Its idle RSS
peaked at 32,129,024 bytes and ended at 15,466,496 bytes. The
[launch commands](#apple-silicon-startup-with-distribution-comparisons)
apply to this build too. These numbers leave the 8 GiB M1 check open.

## Six studies and the first numerical load on Apple silicon

The [186 observations](run-mac-d0c93c5.jsonl) use the [same native
executable and machine](#apple-silicon-startup-after-the-comparison-fix)
at `d0c93c5`. Each study used 31 fresh libraries. The first column of
times gives the separate warm-up. The other times are median / p95
seconds from the 30 timed trials. Answer includes import, preparation,
preview, fit and persistence. Replay excludes export. CPU sums the 30
trials, including each export and replay. All runs returned the expected
result and replayed with identical hashes. No timed p95 or resource
limit was exceeded. **The initial Assay warm-up took 17.270 s**.

Memory and storage are maxima in MiB over all 31 observations per
study. The worker share compares the largest worker reading with its
reservation. Tree RSS is sampled, while process peak is a high-water
reading for an individual process. They can differ in either direction.
The sampler found at least 26,459,721,728 free bytes. This host had
network access. Workers ran with their normal sandbox and the service
used loopback. Other builds and the large sort ran concurrently.

| Study | Warm-up to answer | Timed answer | Fit | Replay | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 0.166 | 0.127 / 0.239 | 0.072 / 0.109 | 0.073 / 0.125 | 21.11 |
| B | 17.270 | 2.979 / 3.381 | 2.208 / 2.412 | 2.439 / 2.974 | 180.14 |
| legacy | 1.310 | 1.325 / 1.460 | 0.982 / 1.077 | 0.980 / 1.079 | 82.52 |
| near-limit | 2.081 | 2.056 / 2.232 | 1.474 / 1.621 | 1.449 / 1.541 | 120.00 |
| C | 4.326 | 4.404 / 4.833 | 3.494 / 3.888 | 3.968 / 4.200 | 269.72 |
| C64 | 6.045 | 6.150 / 6.835 | 3.477 / 4.254 | 5.590 / 6.425 | 369.39 |

| Study | Tree RSS | Process peak | Worker | Saved | Scratch | Worker share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 54.89 | 61.02 | 23.05 | 0.08 | <0.01 | 7.20% |
| B | 158.02 | 126.58 | 125.97 | 0.09 | 0.02 | 17.89% |
| legacy | 227.16 | 194.45 | 194.44 | 18.57 | 8.15 | 60.76% |
| near-limit | 263.83 | 232.48 | 232.48 | 24.28 | 8.15 | 72.65% |
| C | 196.86 | 164.42 | 164.39 | 39.77 | 21.74 | 23.35% |
| C64 | 197.36 | 164.42 | 164.38 | 53.69 | 34.02 | 23.35% |

C and C64 read 120,000 records and returned the same core beginning
`1abbb0496559`. Import and freeze at p95 took 1.045 and 2.752 s
respectively. Each of the 31 complete Assay calculations reported the
same core beginning `87b890056aeb`. The first one spent 0.930 s
preparing the table and 16.340 s on preview and fitting. Its fresh
replay took 2.700 s.

To reproduce the numerical checks and [peak rules](#check-a-short-memory-peak)
from the current checkout, run the commands below. In a full clone the
second command reads historical inputs as bytes and checks the digest
of the measurement code at `d0c93c5`. A shallow checkout can verify the
raw records but cannot independently reconstruct those sources.

```sh
python3 -B tests/performance/report.py docs/evidence/run-mac-d0c93c5.jsonl
python3 -IB tests/maintenance/evidence.py
```

The capture also passed `--require-current` using the reader at its
own revision. A later change to `report.py` changes the measurement
digest. Use that flag with [new observations](#capture-and-verify-the-six-studies)
and their original checkout. It cannot authenticate a publisher.

### Measuring installation separately

The first Assay wait matters even when the next 30 studies meet the
8 s p95 target. On a new copy of the same verified runtime, loading the
statistics module alone took 16.057 s elapsed with 1.671 s process CPU.
A second interpreter took 1.678 s with 1.605 s process CPU. No file or
study was supplied to either interpreter. Afterward, two complete Assay
answers in new libraries took 2.971 and 2.862 s. This diagnostic isolates
a wait before data processing. It does not identify the operating system
event responsible or measure a service request.

At `1f529c4`, the installer runs `./litecompute probe --numerics`.
After the inventory and containment checks, the probe takes seven fixed
observations through table validation, typed storage and a Welch fit.
It checks the difference of 2 mg/L, df of 5, standard error, test
statistic, interval and probability. It exits without opening a server
or saving a study. A missing confirmation fails installation.

In a separate, clean local clone on this M1 Pro, the following commands
used previously verified inputs, including the compiler and Go modules.
The host still had a network connection.

```sh
LC_SETUP_TIMING=1 LC_OFFLINE=1 GOPROXY=off python3 -B packaging/install.py
python3 -B tests/contract/installation.py ./litecompute
python3 -B tests/performance/workloads.py build/darwin-arm64/litecompute --single B
```

Setup took **43.605 s**, including 7.931 s preparing the compiler,
0.013 s for modules and 18.958 s for the full probe. Three studies
started after setup in separate fresh libraries.

| Study | Time to answer (s) | Preview and fit (s) |
| --- | ---: | ---: |
| First | 2.808 | 2.090 |
| Second | 2.798 | 2.066 |
| Third | 2.772 | 2.064 |

These observations describe this installation only. They cannot establish
a p95 or guarantee a warm filesystem at the next launch. The packaged
executable matched the one tested here, SHA-256
`1c065810c2d518c1771d7bc365567dd98da5c02cb27c3492ff1195afa137e765`.
The 57,688,460-byte unsigned archive passed the same calculation, two
fresh Motion replays and 15 altered-runtime checks. The reader rejected
80 inconsistent records, entries or file types. The
[installer checks](../../tests/maintenance/compiler.py) also reject
a silent success, failure status, truncated or extra output, unexpected
diagnostics, a missing executable and a timeout.

## Thirty timed large tables and three additional runs

The [34 observations](spill-large-mac-368aaf3.jsonl) cover the executable
and six measurement files at `368aaf398d9efa18bbb2fe6f374d48e1ec56cdcc`.
Every launch used a fresh empty library and a new 5,200,000,150-byte
source with 10,000,000 records and 40 numeric fields. The large profile
allowed a 768 MiB query buffer, 1,536 MiB for a heavy worker and 8 GiB
for scratch. The 16 GiB M1 Pro ran macOS 26.0.1 with low power mode off
and a local APFS disk. Other builds and tests ran concurrently. File
caches could be warm. At least 36,331,003,904 bytes were available
at the start of each launch. Workers denied external connections. The
host had network access and no cgroup limit. The four-core x86-64
workstation with an 8 GiB service cap still needs its own run.

Executable SHA-256
`aa2d6ccc1f1617141ac01db90d53360029c91cae9eb64d382919f96f6ad8b38a`.
The combined measurement fingerprint was
`9177729f49c7e86627e22a1adc5395d0fe8cbb3c4c17b81a637eafd12c726d3b`.
Each launch produced the expected source and typed digests, 100,000
selected records, all 100 group totals and the ordered output. Every
dense fit stopped before allocation with `DESIGN_LIMIT` within
1.522 s. Each scratch directory emptied. No stage exceeded 540 s.

The first launch warmed up the system. The next 30 used 12,615.751
CPU seconds in child processes after source generation. The table gives
elapsed seconds across those 30 trials. The p95 is the 29th ordered time.

| Stage | Median | p95 | Maximum |
| --- | ---: | ---: | ---: |
| Upload | 11.307 | 12.711 | 13.249 |
| Validate | 204.311 | 214.438 | 217.083 |
| Filter | 55.861 | 58.807 | 59.537 |
| Group | 11.871 | 12.293 | 12.647 |
| Sort | 159.967 | 168.405 | 171.102 |

The three further runs used the same executable, inputs, driver and
checks. The [extended series check](../../tests/performance/report.py)
includes these launches when looking for resource and deadline excesses.
They have no effect on the timing percentiles above.

| Trial | Upload | Validate | Design refusal | Filter | Group | Sort | CPU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 31 | 10.169 | 186.466 | 0.611 | 53.254 | 11.770 | 151.280 | 405.153 |
| 32 | 11.357 | 193.905 | 0.628 | 54.945 | 11.757 | 153.089 | 412.205 |
| 33 | 10.699 | 193.290 | 0.638 | 54.155 | 11.824 | 144.215 | 406.873 |

The following maxima are in bytes. The process tree includes workers.
The child high-water mark is for a single process. Samples can miss short
peaks, and the maxima need not coincide. Scratch includes spill. Library
allocation excludes the separate generated source, which the driver removes
after the upload.

| Trials | Tree RSS | Worker RSS | Child high water | Scratch | Spill | Staging | Library peak | Steady |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| All 34 | 1,482,883,072 | 1,455,865,856 | 1,467,695,104 | 3,964,477,440 | 1,091,665,920 | 5,213,528,064 | 9,597,022,208 | 5,648,363,520 |
| 31 | 1,074,380,800 | 1,046,708,224 | 1,046,708,224 | 3,893,501,952 | 1,077,280,768 | 5,200,986,112 | 9,459,544,064 | 5,632,585,728 |
| 32 | 1,243,512,832 | 1,215,758,336 | 1,215,758,336 | 3,892,719,616 | 1,069,252,608 | 5,188,354,048 | 9,463,345,152 | 5,636,730,880 |
| 33 | 1,206,140,928 | 1,179,598,848 | 1,179,598,848 | 3,893,526,528 | 1,091,665,920 | 5,209,358,336 | 9,467,572,224 | 5,640,957,952 |

The peak worker sample used 90.39% of its reservation and the peak scratch
sample used 46.15%. These measurements cover one active calculation at
a time. They cannot establish whole-service memory use with four workers.

### Verify the large series

Use the [independent generators](#ten-million-records-with-active-maintenance-checks)
for the two large reference files. With the current source and full Git
history, run the following checks.

```sh
python3 -B tests/performance/report.py --require-drills docs/evidence/spill-large-mac-368aaf3.jsonl
python3 -IB tests/maintenance/evidence.py
```

The second command compares each capture with a recorded file checksum.
For measurements that include an instrument fingerprint it also reads
the corresponding source objects from Git and hashes them in the original
order. It skips that source comparison in a shallow clone. The series
check rejects repeated combinations of CPU and stage times even if the
trial numbers have been edited. These checks detect accidental replacement
or duplication. Independent measurement and review remain necessary.

## Six studies in a disconnected arm64 container

The [186 trials](run-linux-d0c93c5.jsonl) used the first
[offline image](rebuild.md#verifying-the-installed-tree-and-calculation-in-a-disconnected-guest)
at `d0c93c5` on the same 16 GiB M1 Pro as the [macOS
measurements](#six-studies-and-the-first-numerical-load-on-apple-silicon).
The small service ran under Docker with one CPU, 1 GiB and no swap.
A separate client shared its loopback network. The guest had no
external interface. The ext4 test volume began with 3,281,964 KiB
available. The minimum reading after a run was 3,304,144,896 bytes.
Each launch used a new library. We left host power and OS caches
alone. Native builds and other tests ran concurrently.

Each study had a separate warm-up and 30 timed trials. All 186
answers and fresh replays passed, with no reported limit violation.
The longest timed Assay answer was 3.541 s. The two Factorial widths
had the same numerical core beginning `d0e6c3c4e574`.
It differs from the macOS core. Treat an exact match on one machine
and a tolerance check across machines as separate results.

Times are seconds. Each pair shows median / nearest-rank p95. Answer
includes preparation, preview, fitting and persistence. Fit includes
preview. Round trip covers export and fresh replay. CPU sums the
service and worker usage over the 30 timed trials, excluding the client.

| Study | Warm-up to answer | Answer | Fit | Round trip | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 0.052 | 0.065 / 0.113 | 0.032 / 0.046 | 0.053 / 0.084 | 19.94 |
| B | 2.467 | 2.766 / 3.173 | 2.140 / 2.461 | 2.363 / 2.572 | 169.23 |
| legacy | 1.305 | 1.334 / 1.626 | 1.001 / 1.151 | 1.046 / 1.416 | 87.80 |
| near-limit | 2.081 | 2.042 / 2.225 | 1.469 / 1.543 | 1.542 / 1.784 | 123.22 |
| C | 4.536 | 4.919 / 5.390 | 3.923 / 4.291 | 4.670 / 4.941 | 305.12 |
| C64 | 6.175 | 6.607 / 7.246 | 3.960 / 4.474 | 6.431 / 7.759 | 411.51 |

Resource maxima include all 31 trials in each row. Values are MiB
except for the final column, which compares the largest worker
measurement with its reservation. RSS sums resident pages and can
include shared pages. The cgroup measures charged memory, including
file cache. Their peaks can occur at different times. Saved gives
the steady increase in file lengths over an empty library. Scratch
covers allocated blocks in the worker directory. Staging, catalogue
and journal are measured separately.

| Study | Tree RSS | Worker peak | Cgroup | Saved | Scratch | Worker share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 117.03 | 88.23 | 52.51 | 0.02 | <0.01 | 27.57% |
| B | 141.35 | 108.93 | 98.25 | 0.04 | 0.02 | 15.47% |
| legacy | 196.05 | 167.05 | 215.64 | 18.53 | 8.15 | 52.20% |
| near-limit | 257.38 | 230.04 | 266.79 | 24.24 | 8.15 | 71.89% |
| C | 179.01 | 150.32 | 174.41 | 39.90 | 21.83 | 21.35% |
| C64 | 178.30 | 148.88 | 191.18 | 53.83 | 33.29 | 21.15% |

The maximum simultaneous disk allocation across the five tracked
locations was 79,601,664 bytes during C64. The staging directory
peaked at 19,857,408 bytes, the catalogue at 147,456 bytes and its
journal at 57,344 bytes. The remaining two locations hold objects
and scratch. Individual peaks need not coincide.

The highest readiness p95 was 0.883 s. The largest charged memory
reading was 279,752,704 bytes during the near-limit test. C and C64
took 1.223 and 3.000 s through freeze at p95. Their fresh replays
took 4.853 and 7.660 s at p95. The separate startup test counts
new launches with a longer idle observation.

Recompute all summaries and verify the captured answers with

```sh
python3 -B tests/performance/report.py docs/evidence/run-linux-d0c93c5.jsonl
python3 -IB tests/maintenance/evidence.py
```

A full clone additionally checks the historical measurement code.
These results apply to this guest, workload and build. They do not
qualify the reference x86 machines or establish hosted performance.

## New libraries with a full Linux idle trace

The [startup record](cold-d0c93c5.jsonl) covers 20 clean small
libraries on the same [disconnected guest](#six-studies-in-a-disconnected-arm64-container)
and executable at `d0c93c5`. The test client and reader came from
`6cd644f`. Readiness includes isolation checks. We retained every
reading in the idle interval on the twentieth launch. The summary
reader derives CPU from monotonic elapsed time and the service counter.
It checks the sample intervals, every worker count, the maximum RSS
and the cgroup readings. The original readings carry no process IDs.

| Measurement | Linux arm64 |
| --- | ---: |
| Ready, median / p95 / slowest | 0.613 / 0.634 / 0.826 s |
| Maximum tracked empty allocation | 110,592 bytes |
| Service CPU, 20 launches including idle | 10.110202 s |
| Overall cgroup peak, including startup workers | 52,703,232 bytes |
| Idle samples / longest gap | 301 / 1.011 s |
| Idle interval / CPU time | 301.288389 s / 0.119141 s |
| Idle CPU as a share of one core | 0.03954% |
| Workers at every idle reading | 0 |
| Peak / final RSS while idle | 32,124,928 / 27,963,392 bytes |
| Peak / final cgroup charge while idle | 23,252,992 / 19,058,688 bytes |

Run `python3 -B tests/performance/report.py docs/evidence/cold-d0c93c5.jsonl`.
The [evidence check](../../tests/maintenance/evidence.py) also verifies
the startup files and ties both platforms to their respective timed
executables. The [Mac startup](#apple-silicon-startup-after-the-comparison-fix)
used a separate native sampler.

## Repeating the spill series with measured CPU limits

[These 31 independent containers](spill-raw-linux-6cd644f.jsonl)
used `6cd644f6d76a1027c7f0c9386d07f4c232369ea8` and the same
[dedicated virtual disk setup](#spill-on-a-dedicated-virtual-disk).
The Linux arm64 guest had loopback only, three virtual CPUs, 4 GiB
of RAM and no swap. The physical host was a 16 GiB Apple M1 Pro.
Concurrent builds and tests could affect timing and filesystem caches.
At least 8,505,733,120 free bytes were available before each trial.
We observed the following on every stage of every trial.

* The private cgroup had a CPU budget of 200,000 µs per 100,000 µs
  period and an affinity mask allowing three CPUs. The effective
  quota was two cores.
* `memory.max` was 1,073,741,824 bytes including the service, workers,
  input generator, client, charged filesystem cache and kernel memory.
  Docker warned that it could not impose a separate swap limit. No
  swap device was active. No parent pressure threshold was requested.

Local image ID `7ad12ca910a6d060cb85b809470064d07ffd594e4a6730b1fc69634528da5bd7`.
The executable SHA-256 was
`f8f33371633e083043c8dc2bffa5ffd24a0fcfb3fedd2a03b116cbc6bb39c895`.
The timing columns in seconds separate the warm-up from the next 30
fresh trials. Each source had 1,500,000 rows, 20 fields and 390,000,070
bytes. The DuckDB query buffer limit was 192 MiB.

| Stage | Warm-up | Median | p95 | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Upload | 0.874 | 0.597 | 1.293 | 1.939 |
| Validate | 20.239 | 21.806 | 22.876 | 23.423 |
| Filter | 7.542 | 7.903 | 8.869 | 9.041 |
| Group | 2.319 | 2.475 | 2.642 | 2.820 |
| Sort | 16.489 | 17.002 | 18.293 | 19.477 |

The 30 timed runs used 1,536.046 CPU seconds after source generation.
All 31 matched the input, validation, filtering, 100 independent
group totals and ordering checks. All refused the dense design in
under 0.402 s, spilled to disk and emptied scratch and staging.
Combined sampled RSS reached 515,244,032 bytes, worker RSS reached
487,469,056 bytes and one process reported a high water mark of
487,587,840 bytes. Maximum disk use was 722,337,792 bytes during
processing and 423,489,536 at rest. Scratch reached 309,280,768 bytes
including up to 60,854,272 spill bytes.

**No measured headroom.** In 30 of 31 containers the lifetime peak
hit the full GiB. The first sample showing that peak occurred after
sorting in 29 trials and after validation in one. The counters recorded
17,394 `max` events and no `high`, OOM or kill events. This result
does not clear the earlier [buffered loop failure](#buffered-loop-storage-after-windowed-writes)
or qualify different hardware.

Run `python3 -B tests/performance/report.py docs/evidence/spill-raw-linux-6cd644f.jsonl`.
The reader at `4989296` agreed with every original summary field. Its
`cgroup` section includes the warm-up in peak and event checks. It
uses the last cumulative reading in each fresh container, checking
earlier readings for regressions. Older records without CPU counters
report `cpu: null`. `tests/performance/guards.py` exercises 20 incorrect
peak, CPU and event sequences.

## Spill after verified original reads

The [31 trials at 3fdeddc](spill-raw-linux-3fdeddc.jsonl) used one fresh
container per trial in the [dedicated disk setup](#spill-on-a-dedicated-virtual-disk).
The guest had three virtual CPUs, 4 GiB of memory, no swap and loopback
only. The host was a 16 GiB M1 Pro. Other tasks ran concurrently. We
retained the host cache and power settings. Each container saw a quota of
200,000 µs per 100,000 µs period and a memory limit of 1,073,741,824 bytes.
The peak includes charged cache, kernel memory, client and fixture
generation. Docker warned that the separate swap limit was unavailable.
Every run checked that there was no active swap device.

The [original reader](rebuild.md#verifying-the-original-reader-on-linux-arm64)
now asks Linux to release pages after verification and use. An upload
still has to fit before that hint can help. The comparison uses the
[earlier series](#repeating-the-spill-series-with-measured-cpu-limits) on
the same type of disk. The results do not isolate that one change or
establish a guarantee about cache eviction.

| Measurement across 31 trials | `6cd644f` | `3fdeddc` |
| --- | ---: | ---: |
| Largest file charge just after validation, bytes | 547,315,712 | 33,837,056 |
| Largest total charge just after validation, bytes | 588,611,584 | 77,025,280 |
| Maximum cgroup peak, bytes | 1,073,741,824 | 977,993,728 |
| Minimum measured headroom, bytes | 0 | 95,748,096 |
| Trials reaching the cap | 30 | 0 |
| Cumulative `max` events | 17,394 | 0 |

All 31 new trials stayed below the ceiling. No `high`, `max`, OOM or kill
events were recorded. The first two rows are point samples and can occur
in different trials. The maximum lifetime charge was already visible at
the end of validation. The new result leaves **91.3 MiB** of measured
headroom. The [buffered loop failure](#buffered-loop-storage-after-windowed-writes)
remains a separate result.

Each input had 1,500,000 records, 20 fields and 390,000,070 bytes. The
192 MiB query buffer forced spill. Validation, the 15,000-row filter,
100 group totals and full ordering matched the independent digests.
The dense design was always refused in under 0.362 s. Every stage
met the 110 s target. Durations are seconds. Median, nearest-rank p95 and
maximum exclude the single warm-up.

| Stage | Warm-up | Median | p95 | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Upload | 0.547 | 0.566 | 0.661 | 0.835 |
| Validate | 20.768 | 21.138 | 22.390 | 22.490 |
| Filter | 7.958 | 7.688 | 8.406 | 8.745 |
| Group | 2.328 | 2.523 | 2.801 | 2.902 |
| Sort | 16.510 | 16.847 | 18.250 | 18.977 |

The 30 timed trials consumed 1,499.877 child CPU seconds after
source generation. Peak sampled service and worker RSS was 527,446,016
bytes combined. The largest sampled worker was 496,922,624 bytes.
The separate process high water reading was 496,766,976 bytes. Each
trial started with at least 9,606,733,824 free bytes. The library
reached 722,345,984 bytes while working and 423,489,536 at rest.
Scratch reached 309,235,712 bytes, including up to 59,871,232 spill
bytes. Staging reached 390,004,736 bytes. Both were empty at the end.

* Revision `3fdeddcf4b17524b465f40c393a8375a4c44b9cf`
* Image ID `02098906329fdb1a1f45dd2e513fb22ac791a44c4d1e3d42b925520b120bd7a7`
* Executable SHA-256 `ec38fc8b1b6c1ff33e3f028698b5731b7d77bcc7511243897f162449f1d9a5fc`
* Measurement sources SHA-256 `e1567d988faec8ecb5c523967884ad824fec1c780f5333b0c88f7d19e33b1c06`

To reproduce the summary and test pressure accounting, run the following
from the project directory. The last command checks that earlier failures
are still detected.

```sh
python3 -B tests/performance/report.py docs/evidence/spill-raw-linux-3fdeddc.jsonl
python3 -B tests/performance/guards.py
python3 -B tests/performance/exceeded.py
```

## One GiB across a change to field annotations

The [local administration record](upgrade-06b8831.json) covers the
upgrade from `5cd82433b4cb29a7850dba7eaaffa7173e0f55e5` to
`06b88314580e01d53b50bef65be5450a18350af2`. These are two Apple
silicon builds of format 2. The test used the laptop profile on a
16 GiB M1 Pro with other tests active. No provider was connected.
There were 16,794,492,928 bytes free at the start. The client at
`4b244d4` first refused the executables in reverse order. To reproduce,
use the two binaries identified by their SHA-256 values in the record,
with at least 6 GiB free in a private temporary directory.

```sh
python3 -EsB tests/performance/admin.py --field-annotations "$old" "$new"
```

| Phase | Seconds |
| --- | ---: |
| Prepare Motion, Assay, Factorial and eight 128 MiB files | 33.806 |
| Write backup | 3.675 |
| Verify backup with the incoming binary | 0.755 |
| Independently read and hash the catalogue and objects | 0.568 |
| Stop through end of backup checks | 5.003 |
| Check whether migration is needed | 0.759 |
| Stop through update readiness | 6.849 |
| Stop through rollback readiness | 6.660 |
| Entire change including replay and rollback | 39.283 |
| CPU including preparation | 65.640 |

The timing windows overlap. The backup contained 1,097,714,456
verified bytes and used 1,097,785,344 bytes on disk. Preparation
reached a sampled 338,788,352 bytes RSS across the service and its
workers, including up to 303,890,432 bytes for a single worker.
The maximum observed library size was 1,233,039,360 bytes. Scratch
reached 135,143,424 bytes and staging reached 134,217,728 bytes.

No spill blocks were seen at the disk polling interval of about
40 ms or longer. Brief allocations could escape sampling. The first
report check required positive spill for this backup test and
rejected the record. The [revised check](../../tests/performance/admin_records.py)
pins both original reports and requires an integer spill count
between zero and the observed scratch peak. It rejects 34 changes
to this report and 26 to the earlier one. The separate forced spill
test still requires evidence of disk use.

The update retained 27 of 27 hashes on Motion and Factorial, and
26 on Assay. The preparation implementation changed on Assay.
The estimate and diagnostics stayed the same. Each repeat on the
new build matched. Checks on 11 saved versions passed and the
rollback respected a withdrawal made after backup. Local and file
replay on the restored build reproduced the original 27 hashes for
each study.

## Six studies after preserving field annotations on Apple silicon

We measured `06b88314580e01d53b50bef65be5450a18350af2` on a 16 GiB
M1 Pro with macOS 26.0.1, using the laptop profile on AC power
with Low Power Mode off. We left the operating system cache in place.
Other tests and a Linux guest were active. The Mac had network access.
The service used loopback, no providers and sandboxed workers.
This machine does not represent an 8 GiB base M1.

The [20 new libraries](cold-mac-06b8831.jsonl) had median / p95 readiness of
0.549 / 0.865 s, maximum 1.004 s and maximum empty allocation of
102,400 bytes. The last library spent 300.657 s idle with no workers
in 300 samples. CPU use was 0.07453 s, about 0.02479% of a core.
RSS peaked at 31,834,112 bytes during that interval and finished
at 21,168,128 bytes. Across all launches the CPU total was 10.860 s.
Free disk was at least 14,619,160,576 bytes.

The [study series](run-mac-06b8831.jsonl) used 186 more fresh libraries.
There were six warm-ups and 180 timed trials, in 1,059 wall seconds.
A is Motion and B is Assay. The two 50,000-record inputs have eight
and sixteen exact decimal columns. Factorial at C uses a sample ID,
two predictors and the response. C64 adds 60 stored columns.
Both widths fit the same variables on all 120,000 rows.

Each pair below gives median / nearest-rank p95 seconds across 30 trials.
The first answer includes upload, preparation, preview, fit and save.
Each warm-up is separate. CPU sums all 30 timed lifetimes through
export and replay. The memory and disk figures are maxima in MiB
across **all 31** observations. Single process is a process high-water
reading. Tree and worker RSS are samples. Worker share is the
proportion of the reserved worker memory used at the sampled peak.
Saved is the increase above an empty library. Library includes temporary
files observed during the study. Peaks need not coincide.

| Study | Warm-up answer | Freeze | Fit | Answer | Replay | Export + replay | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 0.114 | 0.050 / 0.065 | 0.066 / 0.079 | 0.117 / 0.136 | 0.068 / 0.075 | 0.080 / 0.089 | 19.28 |
| B | 2.750 | 0.707 / 0.742 | 2.071 / 2.214 | 2.777 / 2.947 | 2.281 / 2.561 | 2.295 / 2.575 | 169.61 |
| legacy | 1.237 | 0.315 / 0.342 | 0.919 / 0.968 | 1.245 / 1.280 | 0.914 / 1.088 | 0.930 / 1.107 | 78.75 |
| near-limit | 1.936 | 0.563 / 0.611 | 1.390 / 1.431 | 1.949 / 2.071 | 1.380 / 1.472 | 1.407 / 1.499 | 115.57 |
| C | 4.121 | 0.855 / 1.073 | 3.236 / 3.399 | 4.093 / 4.473 | 3.681 / 3.981 | 3.732 / 4.032 | 256.55 |
| C64 | 5.573 | 2.395 / 2.624 | 3.270 / 3.385 | 5.657 / 6.079 | 5.240 / 5.454 | 5.317 / 5.532 | 351.79 |

| Study | Tree RSS | Single process | Worker sample | Worker share | Saved | Scratch | Library |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 54.80 | 61.12 | 22.95 | 7.17% | 0.03 | <0.01 | 0.18 |
| B | 158.30 | 126.36 | 125.92 | 17.89% | 0.10 | 0.02 | 0.23 |
| legacy | 218.56 | 186.78 | 186.78 | 58.37% | 18.57 | 8.15 | 26.82 |
| near-limit | 266.73 | 233.30 | 233.30 | 72.91% | 24.28 | 8.56 | 32.94 |
| C | 196.33 | 164.02 | 163.98 | 23.29% | 39.77 | 21.74 | 61.61 |
| C64 | 196.00 | 163.83 | 163.77 | 23.26% | 53.69 | 34.28 | 75.72 |

All numerical, replay, timing and resource checks for this series passed.
The least free space was 14,283,771,904 bytes. The largest sampled
worker used 72.91% of its 320 MiB reservation. The new run reused
the installed numerical libraries. It does not replace [first-load
measurements](#measuring-installation-separately) or cover package
acquisition. The executable SHA-256 was
`2d93c7b80a908f336fdf0559e5f2d02b13323bba6ac7ad177be78ffbb379bd68`.
The [evidence checker](../../tests/maintenance/evidence.py) checks the
two files, expected values, thresholds and measurement code. To print
both tables, use the following command from the checkout.

```sh
python3 -B tests/performance/study_table.py \
    docs/evidence/cold-mac-06b8831.jsonl docs/evidence/run-mac-06b8831.jsonl
```

## Spill with field annotations on Apple silicon

We repeated the laptop workload on the same 16 GiB M1 Pro under
macOS 26.0.1. The host used AC power with Low Power Mode off. A Linux
guest and other tests ran concurrently. The host had network access.
The study used only loopback and local data. No operating system cache
was cleared. These are native readings on this machine only.

Revision `06b88314580e01d53b50bef65be5450a18350af2` took 1,426 wall seconds
for [31 new libraries](spill-mac-06b8831.jsonl). The 390,000,070-byte input
has 1,500,000 rows and 20 fields. Each trial verified the source
digest, all typed outputs, the refusal of a dense fit, a 15,000-row
filter, 100 group sums and the complete sort. Scratch files were
reclaimed every time.

The table gives seconds across 30 timed studies after one warm-up.
The p95 is the 29th ordered duration. Aggregate CPU time in the
timed studies was 1206.758 s.

| Operation | Median | p95 | Maximum |
| --- | ---: | ---: | ---: |
| Upload | 1.081 | 1.518 | 1.780 |
| Validation | 17.341 | 19.488 | 19.944 |
| Filter | 5.628 | 6.122 | 6.135 |
| Group sums | 1.954 | 2.055 | 2.082 |
| Sort | 13.826 | 14.773 | 14.994 |

Across all 31 studies the peak sampled process tree RSS was
542,228,480 bytes. The highest individual process reading was
524,386,304 bytes and the largest worker sample was
521,322,496 bytes. Maximum observed scratch was 319,684,608 bytes.
Spill peaks ranged from 24,772,608 to 33,095,680 bytes.
The library reached 742,424,576 bytes, with up to 439,840,768 bytes
retained after cleanup. Free space at admission was at least
14,607,302,656 bytes.

Check the series from a checkout with its history. The evidence check
also verifies the measurement code and matches the executable to the
other timing series for this platform.

```sh
python3 -B tests/performance/report.py docs/evidence/spill-mac-06b8831.jsonl
python3 -B tests/maintenance/evidence.py
```

## Six studies with field annotations on Linux

We built `06b88314580e01d53b50bef65be5450a18350af2` offline for Linux arm64.
The guest ran under Apple Virtualization on the same 16 GiB M1 Pro
with AC power. The guest had three virtual CPUs, 4 GiB and only loopback
networking. Swap was off. Each service had one CPU, 1 GiB of cgroup
memory, a new library with a 1 GiB saved-data quota and a dedicated
ext4 test disk. Before each series the disk had 3,281,964 KiB available.
The test client ran outside the service cgroup. Other tests were
active. We retained the host and guest file caches.

Across [20 new libraries](cold-06b8831.jsonl), readiness took 0.573 s at
the median, 0.625 s at p95 and 0.805 s at most. Maximum empty allocation
was 110,592 bytes. The service used 9.945 CPU s across the launches.
The idle window on the last start lasted 301.801 s. All 301 readings
showed zero workers, with at most 1.021 s between readings.
CPU use was 0.228425 s, or 0.07569% of one core. Each interval weights
the reading at its start. The last sample closes the final interval.

| Idle memory in bytes | Time-weighted mean | Peak | Last reading |
| --- | ---: | ---: | ---: |
| Service RSS | 29,366,767 | 32,309,248 | 28,147,712 |
| Cgroup | 21,035,120 | 23,969,792 | 19,378,176 |

The [186 study runs](run-linux-06b8831.jsonl) took 1,369 wall seconds
including six warm-ups. Each run started with a new library. These are
the [same inputs and analyses](#six-studies-after-preserving-field-annotations-on-apple-silicon)
as on macOS. The first table shows each warm-up answer, then median /
nearest-rank p95 seconds across the 30 timed runs. CPU totals for
those 30 lifetimes include startup, export and replay.

The second table gives maxima in MiB across all 31 runs per study.
The worker column is the individual high-water reading. Its share
uses the reserved worker budget. Cgroup includes cache and helpers.
Sampled RSS includes resident shared libraries. The two memory
measures can differ in both directions. Saved gives the change from
an empty library. The last column includes journal, staging and
scratch in the tracked files. Their peaks need not coincide.

| Study | Warm-up answer | Freeze | Fit | Answer | Replay | Export + replay | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 0.055 | 0.032 / 0.055 | 0.030 / 0.037 | 0.062 / 0.095 | 0.036 / 0.047 | 0.052 / 0.069 | 21.70 |
| B | 2.564 | 0.606 / 0.863 | 2.043 / 2.383 | 2.648 / 3.246 | 2.269 / 2.511 | 2.289 / 2.538 | 165.06 |
| legacy | 1.273 | 0.351 / 0.378 | 0.996 / 1.063 | 1.346 / 1.451 | 0.985 / 1.095 | 1.010 / 1.121 | 86.44 |
| near-limit | 2.210 | 0.612 / 0.675 | 1.497 / 1.682 | 2.120 / 2.328 | 1.541 / 1.649 | 1.577 / 1.690 | 126.24 |
| C | 4.748 | 0.988 / 1.324 | 3.831 / 4.232 | 4.808 / 5.507 | 4.477 / 4.871 | 4.537 / 4.939 | 299.27 |
| C64 | 6.177 | 2.668 / 3.093 | 3.843 / 4.578 | 6.516 / 7.782 | 6.198 / 6.643 | 6.292 / 6.752 | 403.53 |

| Study | Tree RSS | Cgroup | Worker peak | Worker share | Saved | Scratch | Library |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 102.10 | 49.27 | 74.28 | 23.21% | 0.02 | <0.01 | 0.18 |
| B | 138.97 | 96.67 | 107.58 | 15.28% | 0.04 | 0.02 | 0.21 |
| legacy | 176.64 | 182.17 | 148.73 | 46.48% | 18.53 | 8.15 | 26.77 |
| near-limit | 260.20 | 264.48 | 229.32 | 71.66% | 24.24 | 8.15 | 32.48 |
| C | 177.12 | 173.40 | 146.29 | 20.78% | 39.90 | 21.83 | 61.82 |
| C64 | 177.14 | 188.51 | 146.55 | 20.82% | 53.83 | 33.20 | 75.95 |

All studies passed the answer, replay, timing and resource checks.
Peak cgroup use was 277,327,872 bytes. The highest measured worker
share was 71.66% of its 320 MiB reservation. Minimum observed free
disk after a study was 3,304,144,896 bytes. The executable SHA-256 was
`32c048d0f6239c3e6a97eace103a57c77125e0cfe1fa847b4e0a03af5cd486b1`.
The [evidence test](../../tests/maintenance/evidence.py) checks the
source and executable digests and reproduces both tables.

```sh
python3 -B tests/performance/study_table.py \
    docs/evidence/cold-06b8831.jsonl docs/evidence/run-linux-06b8831.jsonl
```

## From launch to the first saved result

How long does it take to see a first answer with nothing open? We timed
a new desktop service, library, Chrome process, browser profile and study
on each attempt. Motion (A) and Assay (B) each ran first in their own
library. They alternated for [62 trials](first-mac-249ee0a.jsonl) over
297 wall seconds. The warm-up for each case appears separately.

We used `249ee0ac1fc6e3bb4bdedd6083df2512744141be` on a 16 GiB M1 Pro
with macOS 26.0.1 and Chrome 158.0.8127.108. AC power was connected,
Low Power Mode off, and free space at least 15,318,233,088 bytes. Other
tests ran in a guest at the same time. The executable and dependencies
were already installed. We kept the file cache, read the executable
identity before starting the timer and did not time installation.
The host had network access. The page was confined to loopback, with
no remote provider set up. The [disconnected browser trials](disconnected.md#recovering-after-a-change-to-field-annotations)
use a different platform and a separate service budget.

* **Service** starts just before process creation and ends when the
  application prints the address and pairing instructions.
* **Browser** includes an empty-library measurement, starting Playwright
  and launching headless Chrome. **Pair** opens a new page, enters the
  code and waits for an empty library.
* **Prepare** includes the sample upload, rights confirmation, validation,
  freezing, selection and preview. Motion first encounters a missing
  value. Assay freezes a preparation and checks the independent design.
  Both require an explicit decision on incomplete records.
* **Fit** starts before submitting the analysis. The end requires a
  response from the saved-run endpoint and a visible result heading.
  The full answer time spans all five phases. The test then checks the
  exact Motion hashes or the unrounded Assay estimates and reference
  interval. It also checks for page errors and remaining scratch.

Pairs show median / nearest-rank p95 seconds in 30 timed trials per case.
Read the total directly. Adding separate percentiles would mix trials.
CPU s sums the service and its workers through shutdown across the
30 timed launches. These scripted times exclude human reading time.

| Study | Warm-up | Service | Browser | Pair | Prepare | Fit | First answer | CPU s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 2.927 | 0.505 / 0.515 | 0.482 / 0.532 | 0.391 / 0.428 | 0.565 / 0.815 | 0.138 / 0.151 | 2.097 / 2.310 | 18.445 |
| B | 6.482 | 0.502 / 0.536 | 0.456 / 0.502 | 0.375 / 0.404 | 3.012 / 3.066 | 1.985 / 2.071 | 6.342 / 6.444 | 98.262 |

| Study | Service tree | Individual process | Worker | Browser and driver | Library | Scratch | Saved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 54.781 | 60.953 | 23.109 | 809.781 | 0.168 | 0.004 | 0.070 |
| B | 153.531 | 125.094 | 124.562 | 818.875 | 0.203 | 0.020 | 0.086 |

The second table gives peaks in MiB including both warm-ups. Service tree
RSS includes workers, sampled every 10 ms. The individual process column
uses the operating system high-water reading. Browser RSS samples the
automation driver and descendants every 20 ms, outside the service tree.
Sampling can miss a short peak. Summed RSS can double count shared pages.
Library reports sampled allocated files including temporary data.
Saved is the increase above the initial library after the fit.

All 62 answers passed. The measurement reader rejected 19 substitutions,
including a repeated trial and a one-nanosecond p95 excess before
rounding. The [measurement code](../../tests/performance/first_browser.py)
at `ea1d0bd9146958409efa026df2cec20e1d328022` requires the test tools, Chrome
and a revision-stamped macOS arm64 build. To verify the archived table
or collect a new one in an empty output directory, use these commands.

```sh
python3 -B tests/performance/first_report.py docs/evidence/first-mac-249ee0a.jsonl --table
. tests/maintenance/env.sh
mkdir -m 700 build/first-result
python3 -B tests/performance/first_browser.py "$exe" >build/first-result/times.jsonl
python3 -B tests/performance/first_report.py build/first-result/times.jsonl --table
```
