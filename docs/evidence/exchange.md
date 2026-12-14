# Replaying synthetic exports across systems

Ten trials moved full exports from macOS arm64 into a fresh Linux arm64
library. The Linux client and service ran inside a disconnected network
namespace in a separate virtual machine. Both machines used one numerical
thread and the same dependency versions. The operating systems, BLAS
providers and executable hashes differed. Each import checked the manifest
and the exact source bytes. The full reference diagnostic stream travelled
with the export. The checksum comparison assumes the test operator controls
the source and transfer. It does not establish authorship.

| Build | Image manifest SHA-256 | Motion | Assay | Factorial |
| --- | --- | --- | --- | --- |
| [7508f4c](exchange-7508f4c.json) | `f56085fbaab9560218b5eee657b832ee5811c0d44d9b3df4f834f602d6d6a8bc` | Exact | Within tolerance | Failed |
| [a365502](exchange-a365502.json) | `8c969fef4aff675b0136772142ee216f4fa8dc9c8d3646e1a278740eea367a7e` | Exact | Within tolerance | Within tolerance |
| [559e6dc](exchange-559e6dc.json) | `dae6cd3f7f2ae457be2270e5c4db0411a68b8427f66b308f687f217483390659` | Exact | Within tolerance | Within tolerance |
| [88ceb69](exchange-88ceb69.json) | `268375709930facdc382374c8fbd6f5cb7ab9f466ff6b0ea092a8f35b6edc684` | Exact | Exact | Within tolerance |
| [4cfe54a](exchange-4cfe54a.json) | `3476271ae492d8773a7c9b114a0997c2b8911a31fff1c01e48efce6d6fb3b3dc` | Exact | Exact | Within tolerance |
| [050a1eb](exchange-050a1eb.json) | `401563411fe6ecd062ee21bb49256af1b8196819fe95658348d938df5fc6bcd0` | Exact | Exact | Within tolerance |
| [8463f08](exchange-8463f08.json) | `767c88a51e42c51b0f765be22080e15eb5c8f36de3a22e661d7d51b72a9705db` | Exact | Exact | Within tolerance |
| [796909d](exchange-796909d.json) | `f7c57a63b2de688db3d84b3e08dda93d7f72a42dab674c4a15afd5e1c0b347db` | Exact | Exact | Within tolerance |
| [3f331f1](exchange-3f331f1.json) | `5563ec9cba77c0f7bd4aab3eea6f4ac84a37ff6e7e66111702356dffeae59ee1` | Exact | Exact | Within tolerance |
| [4ed61ad](exchange-4ed61ad.json) | `b2ae9ff51f409d9e8f4541e37a869fb70a22a43b78330e068b4963a5e0ade4a6` | Exact | Exact | Within tolerance |
| [6b939a1](exchange-6b939a1.json) | `f448e330f0d6f58ec1b5ff4b06a1e333352027609a79a8137451a2bdf0e00311` | Exact | Exact | Within tolerance |

The first harness was committed at `e05c499`. The second ran at `a365502`.
The third repeated the transfer after the [large baseline correction](../methods/translation.md).
The Assay probability differed by 5.6 × 10⁻¹⁷. Zero of 240,006 changed
Factorial diagnostic values exceeded the stated thresholds. The guest
recorded a 187,076,608-byte cgroup peak over 10.68 seconds of verification.
The fourth used the [updated Welch calculation](../methods/centering.md).
Motion and Assay retained identical core digests. Factorial had 13 changed
estimate fields and 240,006 changed diagnostic values. Every difference
was within tolerance. The environment changed in all three cases. The
service used 190,320,640 bytes at its cgroup peak in 13.521 seconds of
verification. Reports include up to 64 examples per section and totals
over the complete data. See the [solver comparison
and review boundary](../methods/factorial.md). The second result leaves
the first unresolved for independent review. Other architectures require
separate tests.

The fifth trial followed the change to projected input. The client
recreated all three sources and rebuilt the preparation for Assay.
Motion and Assay matched exactly. Factorial again had 13 changed estimate
fields and 240,006 changed diagnostics. All were within tolerance. The
first reported difference was the environment. Each result had the
cache flag set to false. The guest recorded a cgroup peak of 189,403,136
bytes and 56.688 seconds including verification under concurrent load.
[Repeated timings](performance.md#repeated-fits-after-reducing-input-copies)
give the separate results on the two platforms.

Trials six through eight exported the recomputed result back out of the
destination library. The independent client checked both sides from the
full exports. Motion retained all 22 estimate fields, Assay all 26 estimate
and 35 diagnostic fields. Factorial had 13 differences in 49 estimate
fields and 240,006 in 840,000 diagnostic fields on each transfer. All three
checks agreed with the reported totals and the original tolerances.
The service cgroup recorded 177,250,304 bytes over 17.301 s at `050a1eb`,
233,717,760 bytes over 15.840 s at `8463f08` and 182,525,952 bytes over
12.655 s at `796909d`. The client shared the
network namespace and had a separate memory budget.

## A separate digest for each execution

The ninth transfer at `3f331f1` recorded the runtime settings in both
exports. The independent client hashed each environment file before
checking the two digests in the report, in source and destination order.
The macOS library used Accelerate. On Linux, both statistical workers
reported two OpenBLAS targets named `NeoverseN1` on arm64. Exact Motion
did not invoke a statistical worker. These are names reported by the
libraries inside the guest. They do not identify the physical processor.

| System and study | SHA-256 of environment |
| --- | --- |
| macOS, all three | `270c3ab2af929167d8b0278395078df6242d20c6d4648578e48f5c418b49efc2` |
| Linux, Motion | `842df959b09241e3edb2029d54e89b01f09c51cdfa3e706a0b86bc5a88f803eb` |
| Linux, Assay and Factorial | `de5ceab3a3d0c23bc6c95c5451943bc6bcabda7ef0bd4c00a4eb13d20cb70a19` |

Motion and Assay matched exactly across all 48 estimates and 35
diagnostic fields. Factorial differed in 13 of 49 estimates and 240,006
of 840,000 diagnostic fields. Every change met the original limit. All
three reports identified the environment first and recorded no cache
use. Service peak was 181,149,696 bytes, including workers. Sampling ran
for 14.128 seconds and covered 10.64 CPU seconds after the first sample.
The separate client checked all diagnostic records and both manifests.

## Replaying in both directions

At `4ed61ad5263a3195b523cc37fdd3ea790197e23b` each host made a
fresh export of each study. An independent client on the other system
checked the files, submitted new analyses with no cache, then exported
each result. The [macOS to Linux](exchange-4ed61ad.json) and
[Linux to macOS](return-4ed61ad.json) records include both manifest
digests, execution settings and diagnostic digests. The Linux image
ID was `b2ae9ff51f409d9e8f4541e37a869fb70a22a43b78330e068b4963a5e0ade4a6`.
The service verifying the incoming exports on Linux used 177,336,320
bytes at its cgroup peak over 13.624 sampled seconds. CPU time from
service startup was 10.352 seconds. The separate verification client
is outside that cgroup.

| Study | Changed estimates per direction | Changed diagnostic fields per direction | Numerical verdict |
| --- | ---: | ---: | --- |
| Motion | 0 of 22 | No separate diagnostic stream | Exact |
| Assay | 0 of 26 | 0 of 35 | Exact |
| Factorial | 13 of 49 | 240,006 of 840,000 | Within tolerance |

The first changed layer was the execution environment in all six runs.
Each destination manifest matched the other host's independently created
source manifest. All 77 reported numerical examples in one direction
had the same paths and exchanged binary64 values in the reverse
direction. Each client checked all 120,007 diagnostic records. Apply
the tolerance separately in each direction since it can depend on
the reference magnitude. The [audit script](../../tests/performance/exchange_review.py)
checks both directions, including deliberate changes to 15 copies
of the return evidence. It cannot reconstruct unreported values without
the full exports.

To repeat, follow [Reproduce](#reproduce) first. Then exchange the
source and destination roles. Use a separate empty transfer directory
on Linux and the same build on macOS.

```sh
python3 -B tests/performance/exchange.py build/linux-arm64/litecompute write build/lite-compute-dev-exchange-return
```

Move this directory by the same offline procedure. Verify the received
checksums, keep the files read-only and run on macOS.

```sh
python3 -B tests/performance/exchange.py build/darwin-arm64/litecompute read build/lite-compute-dev-exchange-return
python3 -IB tests/performance/exchange_review.py
```

The first command repeats the study comparison. The second audits the
recorded examples in this repository, independently of your new files.
Our Linux source used `/app/litecompute` inside a read-only container
without networking. The client and producer shared its one-CPU, 1 GiB
limit. Both Linux containers ran in an arm64 guest on the same Mac.

## Independent checks

The [offline audit](../../tests/performance/exchange_review.py) recalculates
the decision for each **recorded example** using decimal arithmetic on
the unrounded binary64 inputs. It checked 858 examples across ten
outbound transfers and one return, including 396 from the first five. The reports include totals and selected
examples. The audit checks the earlier failure explicitly and
rejects inconsistent examples. On `a365502`, `4cfe54a`, `8463f08`, `796909d` and `3f331f1` it also
compares the source and destination core digests with the warm-up and
each of 30 timed repeats on each platform. That covers 930 digests.

Starting with `90e1d95` the [offline review](../../tests/performance/exchange_review.py)
also checks that each sampled field belongs to the corresponding study,
that its position is in range and that reported totals fit the study.
For new transfers it requires the field counts from both exports, the
destination manifest digest and both diagnostic digests. The first five
reports above predate dual export and cannot establish those counts.
Keep the original files if a comparison might be disputed.

The [complete comparison](../../tests/performance/exchange_details.py)
introduced in `b41db31` reads both exports. It checks counts, units,
directions, every estimate field and all 840,035 fields in the two
typed diagnostic streams. Motion uses the independently frozen exact
vectors. For Assay it checks seven measurements, their group assignments
and normal scores, plus the Welch reference. For Factorial it derives
the fitted value, residual, leverage, Cook's distance, flag and normal
score at every record from the balanced design. It then compares
the independently counted differences to the service report.

Run the local exercise with two fresh libraries after building. The
negative case changes the last of 120,000 residuals and updates its
file digest. The independent calculation must still reject it.

```sh
python3 -IB tests/maintenance/evidence.py
python3 -B tests/contract/exchange_check.py ./litecompute
```

## Compare a later build with Apple silicon

The [historical sample](../../testdata/replay-8463f08) is a compact,
lossless extract of the macOS results above at `8463f08`. These are
observations, separate from the analytic, exact and R expectations.
It contains three result files, seven Assay diagnostics and the values
needed to reconstruct 120,000 Factorial records. It carries no runtime
files or credentials. All inputs are synthetic. The [test client](../../tests/performance/portability.py)
reads the old and new results, verifies each against the independent
checks, requires unchanged input, masks and warnings, verifies the
exact method and recipe digests for both versions,
then compares all 97 estimate and 840,035 diagnostic fields. Changed
measurements must meet the [original limits](../methods/precision.md).
It prints counts and maximum absolute changes for each affected field.
A digest difference alone cannot explain whether a result is acceptable.

### Expected version changes

After the [regression update](../methods/regression-units.md), the
earlier test stopped at Assay. Welch had the same recipe but a new
digest for its shared numerical worker. Factorial also moved from
`linear@1.0.3` to `linear@1.0.4`. Motion retained its exact method.
The [independent check](../../tests/performance/study_identity.py)
at `3a5bcb2` reconstructs the old and new recipe and method hashes for
each case. It requires the new source digest from 20 worker files and
the runtime lock. It rejects 21 deliberate substitutions, including a
change to the missing-value policy. Run it with
`python3 -IB tests/performance/study_identity.py`.

The `796909d` results on macOS retained every historical estimate and
diagnostic value. The Linux arm64 results had the same differences as
the new cross-platform transfer above. The comparison with the older
files is an independent audit. Running a new method with a historical
recipe still requires explicit review.

Run `exchange_check.py` as above. It also compares two complete fresh
exports with each other. The comparison to the historical sample covers
only the result, original input hash, and diagnostic streams. It does
not exercise importing an older environment manifest.

To check the compression, read the diagnostic records in order. Store
the first three rows and the following eight-row cycle without `record`
or `normalQuantile`. The record field is one-based. Interpret each score
as an unsigned big-endian binary64 bit pattern and apply four rounds
of integer differences at lag two, with zero before each sequence.
The two interleaved sequences correspond to negative and positive
residuals. The text file stores 20 integers per line. Accumulating four
times restores the exact bits without any floating-point approximation.
The reconstructed 19,764,765 bytes must hash to
`194b92d9f1394786d80a5ea62a745912acf852d40cd73a2a4b133c7b8188fbec`.
The other files retain the original result and Assay diagnostic bytes.
The [original comparison](exchange-8463f08.json) records the core,
diagnostic and manifest digests.

## Two results on Linux amd64

The [six comparisons](deltas-6529b00.json) at `6529b00` used the same
source tree. Two events checked out GitHub's test merge `0ebc7d2`. Each
job compared the installed build with the historical Apple silicon
sample. The table gives the first seven digits of each Factorial core
digest. The JSON file includes the complete digests and job IDs.

| Event | Standalone client | Disconnected container |
| --- | --- | --- |
| [Push](https://github.com/sezeryavuz/lite-compute/actions/runs/49200985241) | `ff7058f` | `a9cdddb` |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49200987827) | `a9cdddb` | `ff7058f` |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49200995358) | `a9cdddb` | `a9cdddb` |

Motion matched the historical result. Assay gave the same difference
of 2 mg/L and 5 degrees of freedom. Its two-sided probability changed
from 0.08000685895839305 on Apple silicon to 0.08000685895839307 on
Linux amd64. Two of 35 diagnostic fields changed by at most 1.12 × 10⁻¹⁶.

Both Factorial results fitted 10, 2 and −3 with R² = 13/14. Compared with
Apple silicon, each had 11 changes among 49 estimates. The two amd64
results agreed on 48 of those 49 fields. Only the difference between
the two solvers (`qrDifference`) varied. It was 3.2550149639305303 × 10⁻¹⁹
for `ff7058f` and 1.5986507754322764 × 10⁻¹⁷ for `a9cdddb`, both within
10⁻¹² of zero. The jobs also found 120,000 changes each in leverage and
Cook's distance and 19,405 in the normal scores relative to Apple silicon.
All 840,000 fields met the numerical limits. **Bitwise agreement across
these runners failed.** The measurements cannot identify the cause.

### Check the observations offline

Run `python3 -IB tests/maintenance/observations.py` from the checkout.
The jobs recorded absolute differences, so a number could have moved
in either direction. The [verifier](../../tests/maintenance/observations.py)
enumerates both possibilities and adjacent binary64 values that give
the same rounded difference. It found exactly one assignment matching
each digest among 2 possibilities for Assay and 66,560 and 2,048 for
the two Factorial results. It checks the reconstructed estimates against
the separate R and analytic references. This procedure relies on the
fixed field types of these synthetic studies. It cannot reconstruct raw
diagnostic records from counts and maxima, or authenticate a job log.
Keep the full export and environment when investigating a real change.

## Reading a new comparison

The [comparison client](../../tests/contract/exchange_check.py) at
`316936e` adds the diagnostic SHA-256 and the observed big-endian
binary64 bits for each changed synthetic estimate. A fixed set of field
names limits this output. The test also records the operating system,
architecture, BLAS family and which of five instruction features were
available. This provides a way to compare jobs without inferring the
sign of an absolute change. CPU features alone cannot establish which
implementation the library used. The older six jobs lack these fields.

Motion has a diagnostic checksum but no separate diagnostic file in its
exact export. For both Motion studies the [independent calculation](../../tests/science/motion_diagnostics.py)
checks all five values, fitted positions, leverages and residuals against
the REST result. For t = 0 through 4 the diagonal of the projection is
1/5 + (t−2)²/10. Raising the measurement at t = 4 by one metre adds
(t−1)/5 metres to the fitted line at t. Hash the five JSON lines,
including the final newline, and compare with the receipt. For Assay
and Factorial, hash the actual diagnostic file. Keep this check separate
from hashing the estimates.

### Comparing the same estimates after the method change

At `e48b687`, the [push client](https://github.com/sezeryavuz/lite-compute/actions/runs/49212219788/job/151394318203),
[draft update client](https://github.com/sezeryavuz/lite-compute/actions/runs/49212223488/job/151394329191)
and [draft edit client](https://github.com/sezeryavuz/lite-compute/actions/runs/49212229998/job/151394350764)
all recorded the same estimate bits and diagnostic digests for the three
studies. All three reported OpenBLAS on Linux amd64 with AVX2, AVX-512F
and FMA available. The three [container jobs](disconnected.md#recovery-on-the-new-regression-implementation)
agreed on all three core digests. Only the clients recorded diagnostic
digests and the individual changes.

The [recorded differences](comparison-e48b687.json) from the Apple silicon
sample have the same absolute sizes and counts as the prior observations
for the same core digests. The Factorial discrepancy between the solvers
was 1.5986507754322764 × 10⁻¹⁷. The other earlier value did not recur
in this group. These jobs cannot identify the cause of the earlier
variation. The method digest changed for Assay and Factorial and the
recipe digest changed for Factorial, as [expected](#expected-version-changes).

Run `python3 -IB tests/maintenance/runner_observations.py`. The
[check](../../tests/maintenance/runner_observations.py) decodes each of
the twelve changed estimates, compares its difference and numerical
limits, rechecks the analytic and R targets and computes each core
digest. It then compares the earlier observations and the checkout,
job and installed file records. Eleven alterations must fail. The full
diagnostic rows remain necessary to verify their individual values.

## Reproduce

Build the same revision on each host. On the source host, use a new path.

```sh
python3 -B tests/performance/exchange.py build/darwin-arm64/litecompute write build/lite-compute-dev-exchange-example
```

Transfer just that synthetic directory through an independently verified
offline channel. Keep it read-only and readable by the container user
(UID 65532) on the destination. On a Linux Docker host use the tagged
development image built from the matching revision.

```sh
python3 -B tests/performance/exchange.py lite-compute-dev:arm64 read build/lite-compute-dev-exchange-example
```

The script exits unsuccessfully for unknown, incomplete or out-of-tolerance
results. Keep all failed observations and both environment files locally.
Do not upload any data from private studies.

### Checking the two amd64 clients

The [three new jobs](solver-c98e63b.json) at `c98e63b` produced two
client configurations. The [push client](https://github.com/sezeryavuz/lite-compute/actions/runs/49218440902/job/151414231883)
recorded AVX2 and FMA. The [draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49218443902/job/151414240293)
and [draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49218461166/job/151414295435)
clients also recorded AVX-512F. All three agreed on the diagnostic file
digests and on every changed estimate bit except `qrDifference` in
Factorial. That field is in the estimates. The push client returned the
`ff7058fc` core. Both draft clients and all three [container runs](runner-c98e63b.jsonl)
returned `a9cdddb5`. The two binary64 values agree exactly with the
[paired solver experiment](../methods/factorial.md#changing-only-the-library-target-on-a-native-runner).

Run `python3 -IB tests/maintenance/solver_observations.py`. It checks
the job assignments, validates the changed estimates against independent
references, reconstructs the digests and compares all five traces.
It rejects 16 deliberate changes. The archived data contain synthetic
measurements and job identifiers. They cannot substitute for a signed
attestation or recover the complete diagnostics from a digest.

### Checking an update to preparation

The [old preparation comparison](../../tests/performance/study_identity.py)
stopped after the [shared-label correction](../methods/units.md). The
[Assay source](../../web/examples/assay.csv) has a single numeric field.
Its values, including the two missing observations, do not change.
Record 005 converts from 12000 µg/L to 12.000 mg/L. Record 006 loses
a trailing space in the group name. Reconstruct the ten rows in input
order, their schema, both operations and their single parent. Hash the
12 preparation sources and the runtime lock separately from the analysis
implementation. The preparation digest must change from
`755ae67861750d7f46c19938bf04354265dbace458c48730ac48bb43d84cd2d1`
to `ab9f9ab2b9933923c000761b7b447b0e0a73f4c9b6b5c7e8d883a6047d6d201e`.
The typed digest must remain
`5ed32877cecdf20704733fda4d69e912a1f2f22ca82069d3afbaea3c451b3594`.

At `eed86ee` the independent check rejected 32 substitutions. On macOS
arm64, `exchange_check.py` against `3938a6b` identified changes to method
and preparation for Assay relative to `8463f08`. All 120,007 diagnostic
records were checked. It also rejected a last-record change. This
single-column result does not clear earlier multi-column preparations.

## Observed library targets in the same calculation

The [three observations](targets-931f417.json) compare clients at
`931f417ffe70b438afb5fe7d21b88224e74342bf` and the temporary test merge
`016845a25d68cc4ef0b8ad456c0f57be7becd843`. The checked-out source
trees had the same Git tree ID, `7ff194193ec45f44a3da5cd9ea9b84c4b00a4bfb`.
Linux clients recorded both OpenBLAS reports in Assay and Factorial.
Motion used the exact path and had no such field.

| Run | Client reports for each statistical calculation | Factorial `qrDifference` bits | Client core prefix | Separate container core prefix |
| --- | --- | --- | --- | --- |
| [Branch](https://github.com/sezeryavuz/lite-compute/actions/runs/49229591231) | SkylakeX, SkylakeX | `3c726e625fd5b07f` | `a9cdddb5` | `a9cdddb5` |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49229594976) | SkylakeX, SkylakeX | `3c726e625fd5b07f` | `a9cdddb5` | `ff7058fc` |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49229606527) | Haswell, Haswell | `3c18048ca73b75cb` | `ff7058fc` | `ff7058fc` |

In the middle row, the client and the container ran on separate
machines. A client report tells us nothing about the target selected
inside the container. Similarly each quality job is separate from the
client. All three quality jobs observed two SkylakeX reports on automatic
selection and two Haswell reports in their controlled comparison. The
two possible binary64 values in the table agree with the corresponding
[paired traces](../methods/factorial.md#changing-only-the-library-target-on-a-native-runner).
Both calculations pass the numerical comparison. Identical estimate
bytes across these machines remain **failed**. The two previously
observed diagnostic files have matching hashes.

Run `python3 -IB tests/maintenance/target_observations.py`. This checks
the older synthetic values against independent references, reconstructs
nine comparison reports including their library fields, checks six trace
hashes, and compares the [paired image builds](rebuild.md#linux-installations-at-931f417).
It tests 21 alterations, including moving the client reports between jobs,
forging a target, substituting a container result and omitting a trace.
Job numbers link the reduced records to their public source logs.
The checks cannot authenticate an unsigned observation.

### Identifying changes in the reader

The comparison fix shares reader code with import, preparation and
analysis. Reconstruct the three implementation IDs before running a
transfer with `python3 -IB tests/performance/study_identity.py`. The
script builds each hash from the source bytes and the runtime lock.
For the exact Motion file, the parser hash covers the list containing
only `csv@1.0.0`. For Assay and Factorial it covers the list containing
one pair of `csv` and the new reader ID. At `aa1fcf7` the script rejected 52 changes
including substitution of the earlier parser and a recast study key's
preparation implementation.

The [upgrade helper](../../tests/contract/upgrade.py) independently
derives the old and current CSV hashes for one-source studies. With
an earlier imported table and a new calculation, it expects `parser`
as the first difference and `environment` as the only other differing
layer. It checks all 26 other digests and the entire estimate object.
The next no-cache replay of the reconstructed result must match exactly.
An older table and the original calculation remain intact.

Run `key_names_upgrade.py` and `matching_upgrade.py` in
[the contract directory](../../tests/contract) with the executable at
`931f417` followed by the new executable. For `unit_labels_upgrade.py`
use `c98e63b` first. These three tests need a local browser and use
separate disposable libraries.

### Linux reports at ba396c7

The three independent [GitHub clients](targets-ba396c7.json) all recorded
SkylakeX for both numerical libraries in Assay and Factorial. Each client
reported `3c726e625fd5b07f` as the binary64 encoding of Factorial’s
`qrDifference`. Each of the three separate comparison jobs reproduced
the same diagnostic in automatic mode and the earlier Haswell value in
forced mode. This is still a reproducibility limit. The six
[image installations](rebuild.md#linux-installations-at-ba396c7) passed
their file checks. The first two service drills produced the previously
observed Factorial core starting `ff7058fc` and the third produced
`a9cdddb5`. The container report contains no CPU dispatch label.
A matching digest cannot identify the hardware.

Recheck both sets with `python3 -IB tests/maintenance/target_observations.py`.
The calculation starts with the independent solver study, reconstructs
the expected changed layers for the updated reader and Assay preparation,
and verifies each client's full comparison digest. A job listed as a
client, package check or container test must match the expected role,
revision and run. Preserve both sets for independent review.

## Quoted text across a reader update

At `a14a4dd` a CSV or TSV with a quoted CRLF in the first observation
passed inspection, then stopped with `TABLE`. An identical value in the
second record passed. The intermediate writer used LF. The database
could still infer CRLF from inside the first field. At `5eea65c` the
writer and reader agree explicitly on LF for the intermediate records.
This leaves the input grammar unchanged. A raw carriage return alone
remains invalid in delimited files. An escaped carriage return inside
a JSON string is data.

On macOS arm64 the [four formats](../../tests/contract/text_bounds.py)
gave typed SHA-256 `594b58145ef2d433017e22af4332e5c3fc7ad528de0f79503bcb4d209fca7880`.
Changing only the first embedded CRLF to LF gave
`8daae633f5153433a9c215dfff42b1d45e2d552312b00b2b4092de9d46f4098e`.
The expected rows, partition and both checksums were fixed before
testing the updated reader. The test also compares the pages returned
by the API against those rows. The full export retained the CSV bytes.

The shared source file contributes to three [implementation
identities](../../tests/performance/study_identity.py). The updated
checker rejects 61 substitutions. For Motion all 27 result hashes
stay the same. For a new Assay calculation the reader, preparation
and method hashes change compared with `ba396c7`. For Factorial the
reader and method hashes change. The [comparison client](../../tests/contract/exchange_check.py)
checked 120,007 diagnostic rows and detected a last-row edit.

For the [two-build drill](../../tests/contract/quoted_upgrade.py),
use independently reviewed executables at `ba396c7` and `5eea65c`.
Keep each next to its own runtime. From the newer source tree run

```sh
python3 -B tests/contract/quoted_upgrade.py "$prior" "$current"
```

In this one-source example the saved value spans two lines in the
second record. Both local and transferred replays identified the parser
first. The environment and method also changed. The other 25 result
digests, counts and estimate agreed. A fresh replay using the new
reader matched exactly. Moving the record to the start of the file
changed the typed and used-row hashes and preserved the estimate.
The new library survived restart. Restoring the verified snapshot
into another directory kept a withdrawal, reproduced the earlier export
byte for byte and passed replay under the earlier executable.

### Linux reports at 6b939a1

All three [GitHub clients](targets-6b939a1.json) recorded SkylakeX
for both libraries in Assay and Factorial. Each reproduced the
Factorial diagnostic encoded as `3c726e625fd5b07f`. The separate
solver checks reproduced that value on automatic dispatch and
`3c18048ca73b75cb` on requested Haswell dispatch. Both satisfy the
existing tolerances. The difference remains visible in exact comparisons.

Across the three separate [container trials](rebuild.md#linux-installations-at-6b939a1)
Motion and Assay retained the same core digests. Factorial gave
`ff7058fc` on the branch and `a9cdddb5` on the two PR runs
(first eight hexadecimal digits). The container logs did not include
the dispatch target. Report the observed digests separately from the
other jobs' library labels. The verification script checks the reader
change for Assay and Factorial and the preparation change for Assay
against the archived comparison.

## A second two-way replay

At `6b939a1c30a74189d03590ba34ca4bcf08934467`, the [macOS to Linux transfer](exchange-6b939a1.json)
and [reverse transfer](return-6b939a1.json) repeated the
[paired procedure](#replaying-in-both-directions). All six manifests
matched the independently generated files. Execution environment was
the first difference every time. Motion and Assay agreed exactly.
Factorial stayed within the fixed limits on each of 13 changed estimate
fields out of 49 and 240,006 changed diagnostic fields out of 840,000,
in both directions. All 77 examples reversed exactly, including their
binary64 encodings. The client checked every one of the 120,007
diagnostic records in each direction.

The Linux arm64 guest had no network interface beyond loopback.
The service verifying macOS files ran with one CPU and 1 GiB. Across
499 samples in 13.635 s, mean memory was 74,854,265 bytes and the
cgroup peaked at 180,043,776 bytes. CPU reached 10.457 seconds from
service launch. The verification client ran outside that cgroup.
The client creating fresh Linux exports shared its service's 1 GiB
limit. Both Mac operations used a local library and loopback.

The [review](../../tests/performance/exchange_review.py) pins the four
reports from both paired experiments by digest. It rejected all 15
altered return reports for each pair and checked the source and
destination core hashes against the 186 corresponding Motion, Assay
and Factorial records in the [latest timings](performance.md#fresh-libraries-at-both-widths).
Run `python3 -IB tests/performance/exchange_review.py` from the checkout.

## Read the numerical targets from the same container

Run `python3 -IB tests/maintenance/container_targets.py` offline. It
checks the [report fields](../../tests/performance/study_dispatch.py)
against the public API, exercises saved and fresh receipts and injects
60 changes. The synthetic client strips unreported fields before
printing a summary. It rejects malformed timing, core hashes, library
observations and solver discrepancies outside the original absolute
tolerance of 10⁻¹². Earlier reports without the observation cannot
identify which library ran inside the service.

For a new measurement, follow the [container rehearsal](../operations/hosting.md#measure-before-considering-a-host)
on a compatible Linux host. Find the `studies` entry in the JSON output.

* Motion uses exact arithmetic. It has no numerical library observation.
* Assay and Factorial each report `numerics.arch` and `numerics.targets`
  from their own worker receipts. Keep both names in observation order.
  An empty list means there was no complete recognized pair. The two
  workers can have different observations.
* Factorial also records the big-endian binary64 encoding of the
  difference between solvers, `numerics.solverBits`. This is independent
  of the displayed rounded coefficients. It does not imply a CPU name.

The client reads all three results back after each replacement. It
checks each captured pair and the solver value again on a fresh replay
after restore. Compare across jobs separately. An exact replay within
each job cannot establish identical bytes across machines.

For example, rechecking the three saved Linux arm64 exports from the
[second transfer](#a-second-two-way-replay) at `6b939a1` verified the
three manifest hashes and all 14 parts. The two statistical receipts
each contained two NeoverseN1 observations. Factorial's solver
difference encoded as `3c52ae2b782ae29a`. This is a reading of the
earlier exports. It does not measure a new container.

## Solver reports from the restored containers

The [three Linux amd64 trials](dispatch-4d0ffe1.jsonl) at
`4d0ffe1963fbf5e02f85feb3d92bea9749675522` recorded the library names
and solver values **inside each service**. Both draft jobs checked out
`15efb1bb137d2e52a025c838f07a8d4527bf79bc` with the same source tree.
Every value below comes from its own trial.

| Container job | Assay targets | Factorial targets | Solver bits | Factorial core prefix |
| --- | --- | --- | --- | --- |
| [Push](https://github.com/sezeryavuz/lite-compute/actions/runs/49286615732/job/151642850532) | SkylakeX, SkylakeX | SkylakeX, SkylakeX | `3c726e625fd5b07f` | `a9cdddb5` |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49286624038/job/151642877289) | SkylakeX, SkylakeX | SkylakeX, SkylakeX | `3c726e625fd5b07f` | `a9cdddb5` |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49286641441/job/151642935722) | Haswell, Haswell | Haswell, Haswell | `3c18048ca73b75cb` | `ff7058fc` |

Motion and Assay had equal core hashes across jobs. The two draft jobs
used the same executable and installed inventory. **Factorial failed
exact equality between those jobs.** The solver differences of about
1.599 × 10⁻¹⁷ and 3.255 × 10⁻¹⁹ agree bit for bit with the two
[earlier measurements](#checking-the-two-amd64-clients). Both fit
the existing 10⁻¹² bound. Each container reproduced its own hashes,
target reports and solver value on [replay after restore](disconnected.md#restoring-the-same-amd64-installation).
A library target is a runtime observation. Inferring the processor model
or the accuracy of an unrelated receipt from it would be unwarranted.

Run `python3 -IB tests/maintenance/dispatch_observations.py` from the
repository root. It checks the saved measurements against the earlier
numerical references, requires the recorded exact mismatch and rejects
24 alterations, including replacing the last core with a matching one.
Like the other development records, these observations are unsigned.

### When all three target reports agree

At `18bbfb5` the [three container jobs](disconnected.md#repeating-the-amd64-recovery-after-the-browser-job-split)
all reported SkylakeX for both libraries in Assay and Factorial.
The draft jobs built `41d99c5` with the branch tree. A–C matched
exactly across [these observations](dispatch-18bbfb5.jsonl).
Factorial returned solver bits `3c726e625fd5b07f`, about
1.599 × 10⁻¹⁷, and a core beginning `a9cdddb5` in each case.

The earlier Haswell observation is still a counterexample to universal
bit equality. Run `python3 -IB tests/maintenance/dispatch_observations.py`
to compare both sets with the independent references. It checks 24
alterations per set, including an otherwise consistent substitution of
the other observed solver value and its corresponding core.

### Different targets in two draft jobs

At `f89b778` the [three recovery jobs](disconnected.md#recovery-on-the-two-observed-amd64-targets)
repeated the two earlier numerical results. The draft jobs used
`6b4cdef1f93d9e75e623f7bb108cd46fb2289763` with the same tree,
executable and file inventory. Their Motion and Assay cores agreed.
Their Factorial cores differed.

| Job | Assay targets | Factorial targets | Solver bits | Factorial core prefix |
| --- | --- | --- | --- | --- |
| [Push](https://github.com/sezeryavuz/lite-compute/actions/runs/49325525688/job/151780189689) | SkylakeX, SkylakeX | SkylakeX, SkylakeX | `3c726e625fd5b07f` | `a9cdddb5` |
| [Draft update](https://github.com/sezeryavuz/lite-compute/actions/runs/49325532551/job/151780211687) | SkylakeX, SkylakeX | SkylakeX, SkylakeX | `3c726e625fd5b07f` | `a9cdddb5` |
| [Draft edit](https://github.com/sezeryavuz/lite-compute/actions/runs/49325635085/job/151780574843) | Haswell, Haswell | Haswell, Haswell | `3c18048ca73b75cb` | `ff7058fc` |

Both values again met the independent tolerance, with exact replay in
each container. Cross-target bit equality failed. The [offline check](../../tests/maintenance/dispatch_observations.py)
verifies [the captures](dispatch-f89b778.jsonl) against the earlier
references and exercises 24 changes to the reports.

## Replaying the timed builds in both directions

At `d0c93c527de9ea90d5c073462efa43cab2d60363` the independently
created [macOS exports](exchange-d0c93c5.json) and [Linux exports](return-d0c93c5.json)
each carried Motion, Assay and Factorial. The two arm64 installations
loaded the other's originals into fresh libraries and compared all
parts. The environment differed first in all six cases. Motion
and Assay matched exactly. Factorial matched **within tolerance**.
Its 13 changed estimates out of 49 and 240,006 changed diagnostic
fields out of 840,000 were identical to the [previous
comparison](#a-second-two-way-replay). The counts refer to fields.
The independent comparison read every one of the 120,007 diagnostic
records across A–C in each direction. It also checked that all 77
sampled pairs reversed, down to their binary64 encodings.

We used the [paired procedure](#replaying-in-both-directions) with
a loopback-only Linux guest. The local Docker service verifying Mac
exports ran with one CPU and 1 GiB. Across 510 samples in 14.199 s,
mean charged memory was 72,457,394 bytes and the cgroup peaked at
179,326,976 bytes. Service CPU totaled 10.544 s from launch. Its
client ran separately. The Linux client that created the return set
shared its container limit with the service. Docker warned about
separate swap controls. The guest had no active swap. Native macOS
used local loopback and worker isolation on a network-capable host.

The first return attempt stopped because the test directory lacked
`web/openapi.json`. We restored the schema from the same source
revision and started with a fresh library. A missing contract must
stop the comparison, since the CPU target list comes from that file.
No references or tolerances changed.

Run `python3 -IB tests/performance/exchange_review.py` to verify both
reports, their file hashes and the 15 altered return cases. It also
matches the three numerical hashes to each of the 31 observations
per study on each system in the [timing series](performance.md#six-studies-in-a-disconnected-arm64-container).
The reports are unsigned and cover the synthetic inputs only.

## One target across three more runners

In the [three jobs](disconnected.md#recovery-on-three-skylakex-jobs)
at `723be15` both numerical libraries reported SkylakeX in Assay and
Factorial. The [reports](dispatch-723be15.jsonl) matched across jobs
for all three study digests. The Factorial core began `a9cdddb5ff`
and its solver value was `3c726e625fd5b07f` in binary64, approximately
1.599 × 10⁻¹⁷ above zero. No job exercised Haswell here. The
[earlier cross-target difference](#different-targets-in-two-draft-jobs)
therefore remains open. The verifier at `bcdccb6` also rejected 24
deliberately altered reports for this revision.
