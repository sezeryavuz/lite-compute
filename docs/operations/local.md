# Local installation and recovery

## Choose the boundary

Use a private, encrypted local filesystem, a trusted host and a single owner.
The host administrator can read files and processes. The local application
uses authenticated loopback HTTP. Do not expose this port through a tunnel
or port forward. Keep regulated data out of an unreviewed installation.
Never paste a pairing code into a public report.

The source build targets macOS arm64 and Linux amd64 or arm64. The
[development register](../acceptance.md) separates native runs, guest
tests, cross-builds and missing checks. macOS requires the system sandbox
and Linux requires the supported kernel confinement mechanisms. On Linux
use a compatible glibc system with Landlock ABI 3 or newer, seccomp and
a [unified cgroup hierarchy](https://docs.kernel.org/admin-guide/cgroup-v2.html).
The [pinned engine](https://github.com/duckdb/duckdb/blob/v2.0.1/src/common/cgroups.cpp)
queries CPU and memory limits. The worker grants read access to the two
limit files of its own cgroup when present. A worker on a native system can
have a different cgroup path from one in a container. Building a binary alone does not establish
support. Each worker has to pass the runtime checks. If `probe` fails, stop
on that host and check the platform and [containment tests](../../internal/runner).
There is no unconfined execution mode.

Run the workers from local storage on the target system. Put the runtime
in the built image for Docker. A [Mac-shared directory
trial](../evidence/disconnected.md#runtime-location) failed to read part
of the Python standard library after worker confinement. Check the exact
installed tree, the scratch filesystem and the kernel on the actual
target. Reinstall a verified copy in private storage if needed and rerun
`./litecompute probe` before opening a study. Keep the lock file, worker
files and runtime independent of other installations. Hard links, extra
directories and a replaced lock can prevent startup.

### Check the catalogue build

Run `./litecompute sqlite-info` without a library. It prints the linked
SQLite source ID, version and ordered compile options. Compare the output
byte for byte with the [Linux](../../packaging/sqlite-linux.txt) or
[macOS](../../packaging/sqlite-darwin-arm64.txt) inventory. The Linux
arm64 and amd64 probes produced the same inventory. The macOS compiler
and mutex entries differ.

The coordinator checks the Go driver version, module digest and absence
of a replacement module. It reads the engine information on a new
in-memory connection before any library or maintenance command. A
mismatch stops startup. Keep the existing library intact and verify
the installation. Each new result includes the engine identity, driver,
compile options and SHA-256 of this report in its environment. These
checks identify the selected build. Authenticating the binary itself
still requires a trusted checksum and independent release review.

During open and migration LiteCompute also compares the catalogue's
[SQLite schema table](https://www.sqlite.org/schematab.html) with the
layout obtained by applying the reviewed migrations to an empty memory
database. This includes automatic indexes. An unexpected object, dropped
index or changed table definition stops startup before cleanup. Preserve
the directory and compare it with a verified backup. Do not edit schema
history or try to fix a mismatch with SQL from the affected database.

Keep the live lock, catalogue, journal and research files in the private
library. A second hard link to one of these files makes its ownership
ambiguous. The service also rejects linked state directories and unexpected
WAL or shared-memory files. Preserve unexpected entries for recovery.
To move a library use a verified backup and restore into a new location.

### What happens if the coordinator dies

The process that serves the browser creates each worker. Linux workers
require the kernel's [parent-death signal](https://man7.org/linux/man-pages/man2/PR_SET_PDEATHSIG.2const.html)
to be set to SIGKILL. The kernel watches the creating thread. The Go launcher
[stays on that thread](https://pkg.go.dev/runtime#LockOSThread) until it
has reaped the worker. See [SysProcAttr](https://pkg.go.dev/syscall#SysProcAttr).

On macOS the coordinator holds the sole write end of a private pipe. The
worker checks its parent and descriptor, then exits on end of file. A native
library can delay the thread reading a pipe. The Python worker also arms
[a terminating wall timer](https://docs.python.org/3.13/library/signal.html#signal.alarm)
using the outer profile limit. Observed termination times depend on the
stage and the operating system. A normal cancellation goes through the
coordinator. See the [supervision test](../../tests/contract/supervision.py)
for detached starts, abrupt exit, process observation and startup recovery.

## Build from a clean checkout

Use Git, Python 3.12 or 3.13, a C toolchain, make, curl, tar, a POSIX shell
and trusted CA certificates. Start as an ordinary user at a reviewed commit.
Review [the build inputs](../../packaging) and [third-party requirements](../../THIRD_PARTY.md).
The build acquires pinned Go, modules, CPython and numerical wheels using
public network access. It verifies archives and the runtime tree. It
does not require an account, administrator install or a running database.

```sh
python3 -B packaging/install.py
./litecompute probe
python3 -B tests/science/independent.py
python3 -B tests/contract/motion.py ./litecompute
```

The last three commands work disconnected after the build. The test creates
two temporary libraries on free loopback ports. It checks the original and
corrected measurements, refusal paths, both exports and fresh replay.
`probe` exits successfully without printing any credentials. The checkout
launcher only selects an existing binary in `build/`.

### Verify a numerical installation

The installer also runs `./litecompute probe --numerics`. This includes
the ordinary inventory and isolation checks. It creates a private temporary
directory, reads seven built-in synthetic specimens, materializes a typed
table and runs a two-sided Welch comparison through the same workers as
a study. It opens no library or server and takes no data arguments. Use a
local temporary filesystem with room for the 512 MiB protected reserve
and at least 8 MiB of working space above it. The check removes its own
temporary data before reporting success.

For group A the readings are 10, 11 and 12 mg/L. For B they are 12, 12,
13 and 15 mg/L. Check for **B minus A = 2 mg/L and df = 5**. The
[check](../../internal/runner/installation.go) also verifies both sample
variances, uncertainty, two-sided probability and interval against the
[independent reference](../../tests/science/reference.tsv). A mismatch,
missing component or failed confinement check stops installation. Preserve
the installed tree for inspection. A successful result covers this calculation
only. The [full Assay study](../../tests/contract/comparisons.py) additionally
checks the original 10 records, selection, missingness, units and corrections.

On a new copy the first load of numerical libraries can take several
seconds. Setup includes this time. Starting the service still uses the
ordinary probe. No numerical worker stays resident for subsequent requests.

### Check the build inputs and measure setup

Each run of the installer verifies the pinned Go archive before using it.
It compares the extracted compiler, tools and standard library with that
archive, including file contents and executable flags. Keep the verified
download cache for offline rebuilds. A missing, linked, changed or
additional toolchain file stops setup. Work from a second clean tree
while investigating. Keep the original for review. The installed program
does not need Go. Use a private build directory and a trusted account.
These checks cannot protect against a host administrator or changes
made concurrently by another process.

For a clean build, prefix the install command with `LC_SETUP_TIMING=1`.
Each successfully verified archive fetched in that run reports its
SHA-256, byte count and download time in nanoseconds. The timer includes
any retries and excludes the file verification. The compiler step includes
unpacking when needed. The Go module step measures the download command
including any cache use. It does not measure network bytes. The total
installation time includes these steps, compilation, assembly, notices
and the final `probe` step, including the synthetic calculation. Do not
add the parts to the total. Repeating with
`LC_OFFLINE=1` requires the local archives and modules already acquired.
Retain raw build logs privately. The timings themselves contain no URLs
or local filenames.

### If an archive download stops

Keep the failed build private. An incomplete file cannot populate the
verified cache. Inspect system time, network access, available storage and
certificate trust. For an ordinary timeout, retry the install command after
connectivity returns. A digest mismatch, a linked file or a changed
toolchain needs an investigation. Verify the checkout and lock files
independently before using a new private build directory. Never disable
TLS verification or accept a new checksum just to get past setup.

[The installer](../../packaging/runtime.py) uses HTTPS for each pinned
archive and its redirects. It disables the curl configuration file, limits
connection setup to 30 seconds and lets [curl](https://curl.se/docs/manpage.html#--retry)
retry transient errors up to three times within a 180-second retry window.
An attempt already in progress can finish outside that window.
[Error 35](https://curl.se/libcurl/c/libcurl-errors.html) covers several
TLS conditions. Only the exact receive-timeout message allows a second
curl invocation after one second. If curl is missing, the Python
[URL opener](https://docs.python.org/3/library/urllib.request.html)
has a 90-second socket timeout and one retry for timeouts. There is no
transport switch after failure. Every retry starts with an empty destination.
The installer checks the pinned SHA-256 before moving the verified file
into place. These rules apply to build archives. Go modules and provider
requests have separate controls.

## Start and reopen

**Upgrading a development library** requires an offline [format check
and migration](../maintenance/release.md#migrate-a-format-1-library).
Keep the previous binary and a verified recoverable backup before
upgrading. Initialization only works for a new, empty library.

```sh
./litecompute serve --init --data data
```

The initial command requires a new private library. Use `--port 0` for an
available port, or the default 8761. Visit the displayed loopback URL,
enter the one-time code in the form and leave the terminal running.
The code expires after five minutes. For another session, stop with
Control-C and restart with the same directory and **without** `--init`.

```sh
./litecompute serve --data data
```

Only initialize a different profile with a new library. The default is
`laptop`. `--profile small` is useful for local resource tests. The
stored profile stays in force across restarts. The larger profile requires
a separate host review. Leave provider switches off for offline use.

### Select components and methods

These startup flags apply only to this service process. Keep them in the
operator's launch command for **every** restart. Omitting them selects
all available implementations in the build. Independent numerical holds
and retired versions remain unavailable.

```sh
./litecompute serve --data data --components=core
./litecompute serve --data data --components=core,columnar
./litecompute serve --data data --components=core,columnar,statistics \
  --methods=summary@1.0.0,ols1@1.0.0,welch@1.0.2,linear@1.0.4
```

Use one command at a time. The first admits exact CSV, exact summaries
and the exact straight line. The second also admits general table work
such as JSON or Parquet validation, record pages, joins and unit conversions.
The last includes numerical analysis and restricts it to the four listed
methods across both readers. To exclude just one method from the full set,
use `--disable=welch@1.0.2` in place of `--methods`.

The lists require exact spellings with no spaces or duplicates. An
unrecognized name, missing dependency, repeated option, empty list,
unavailable version in `--methods` or conflicting selection stops startup.
The service still checks the full installed runtime for integrity. It
probes only selected execution paths. Provider access needs its own
authorization. File transfers require the columnar reader.

Older runs and their permitted exports remain inspectable. Replays
and queued work must pass the current selection. On restart, a disallowed
queued operation ends as interrupted. Review it after restoring the
intended launch arguments. See the [interruption test](../../tests/contract/components.py)
and [keyboard walkthrough](../../tests/contract/component_browser.py).

## Assemble and unpack a local archive

There is no official signed release. To rehearse with your own unsigned
candidate, build from a clean commit, record the provenance and keep its
checksums independently. The build environment below uses the locally
installed toolchain. Review the release [decision gates](../maintenance/release.md)
before distributing anything.

```sh
. tests/maintenance/env.sh
make bundle
sh tests/maintenance/package.sh
candidate="$PWD/dist/$(git rev-parse HEAD)/$target"
index=$(shasum -a 256 "$candidate/SHA256SUMS" | cut -c1-64)
python3 -ISB packaging/verify_candidate.py "$candidate" --target "$target" \
    --revision "$(git rev-parse HEAD)" --index-sha256 "$index"
unpacked=$(mktemp -d)
tar -xzf "$candidate/litecompute-$target.tar.gz" -C "$unpacked"
"$unpacked/litecompute/litecompute" probe --numerics
python3 -B tests/contract/motion.py "$unpacked/litecompute/litecompute"
```

A checksum beside the archive detects corruption. Trust in the checksum
requires a separate channel. For an independently approved build, verify
the expected signatures, digest, target and member list before extracting
into a new directory. Keep the binary, worker files, runtime and notices
together. The unpacked `litecompute` takes the same `serve` arguments.

### Check a transferred candidate before extraction

Use a trusted, clean checkout of the expected revision and Python 3.12
or 3.13. Keep the candidate in private local storage with no concurrent
writers. Supply the full expected commit in `revision`, the platform
in `target` and the directory containing the four files in `candidate`.
Get the SHA-256 digest of `SHA256SUMS` through an independent trusted
channel, for example from a reviewed second build. Put that digest in
`expectedIndex`. The local rehearsal above computes it from the same
build, which checks consistency only.

```sh
python3 -ISB packaging/verify_candidate.py "$candidate" --target "$target" \
    --revision "$revision" --index-sha256 "$expectedIndex"
```

The [offline verifier](../../packaging/verify_candidate.py) authenticates
the checksum list against the supplied digest before opening the archive.
It checks all three file hashes before decompressing. It reads the tar
members without extracting them or running the candidate. It checks the
build ID, worker scripts, locked runtime tree, notices, permissions and
installation size, and cross-checks the unsigned provenance and the
package entries and relationships in the SPDX inventory.

Stop on any error. A match covers the listed files and source inputs.
This project-specific check does not identify a signer, certify an SPDX
document for other uses or establish that an executable is safe. Confirm
the source, repeatable builds, signatures and operator approval separately.
Keep the verified directory unchanged until unpacking. Only extract to
an empty private directory on a compatible machine.

## Review a limit change offline

Wait for jobs, provider requests and reviews to finish. Stop the service.
Keep the installation, private proposal and snapshot in separate locations.
Set `library` to the stopped library, `snapshot` to a new backup directory
and `proposal` to an operator-reviewed JSON file outside the checkout.
Use a trusted binary and a private terminal.

For example, these settings reduce a laptop library to 8 GiB saved,
256 MiB per input, a million rows, 128 columns and six places in the
queue. Sizes in the JSON file are bytes. Missing fields retain their
current values. `{}` inspects the current policy. Unknown fields, nulls,
unsupported limits and changes of profile are refused.

```json
{"saved":8589934592,"source":268435456,"rows":1000000,"columns":128,"queue":6}
```

```sh
indexDigest=$(./litecompute backup --data "$library" --out "$snapshot")
./litecompute verify-backup --from "$snapshot" --sha256 "$indexDigest"
./litecompute policy --data "$library" --file "$proposal"
```

Check the snapshot against a separately retained checksum. Read the
`previous` and `proposed` values, saved excess, affected temporary
artifacts, cutoffs, version and attempt excess and reclaimable classes.
A lower saved quota can block new writes. Shorter expiry can make drafts
or downloads inaccessible immediately. Neither permits deleting saved
studies. Keep the prior build and backup for rollback. After approval, set
`reviewDigest` to the exact `revision` from this preview and run

```sh
./litecompute policy --data "$library" --file "$proposal" \
    --confirm "$reviewDigest" --backup-sha256 "$indexDigest"
```

The snapshot must be from this library within the preceding 24 hours.
Check `applied`, reopen without `--init` and verify the recorded values.
If the state changed, review a new preview. Reopening does not select a
different profile. A small library retains its existing overrides, but
an ordinary change cannot raise its retention above the higher of the
recorded duration and that profile's default of six hours for temporary
work or 72 hours for diagnostics. Provider limits have a
[separate procedure](providers.md#free-use-controls).

### Review temporary deadlines

`shortened` counts active deadlines that would move earlier.
`eligibleArtifacts` counts drafts and export handles that would be
expired at review time. Read `reclaimable` for counts and file bytes.
Only files without a surviving reference appear under `unreferenced`.
Deleting a handle need not free any file bytes. Applying a policy updates
deadlines and records the decision. Startup and normal cleanup reclaim
expired objects. Recheck the preview if the deadline or eligible set changes.

Raising the default does not extend an existing deadline. For example,
a new two-hour draft keeps its deadline through a change to six hours
and then four. A new draft created under the six-hour policy is capped
at four hours from its most recent activity. The activity is the upload
or the latest schema review. An export starts at creation. Earlier
synchronous reviews may lack an activity timestamp. For those drafts the
earlier deadline and creation time give a conservative lower bound on
activity. Inspect the proposed expiry before accepting a reduction.

Run `python3 tests/contract/retention_policy.py "$exe"` to test both
directions, stale confirmation, a newly expired upload and a saved
study replay after cleanup. `go test ./internal/catalog -run TestTemporaryDeadlineReview` exercises the one-second transition and
shared files.

### What a lower limit affects

The preview reports `oversizedVersions` and `oversizedReviews` when saved
inputs or temporary drafts exceed the proposed source size, expanded size,
row count or width. Each affected version or draft counts once even if it
exceeds several limits. A previous review cannot authorize a new version
above those bounds. Jobs, transforms and replays recheck their inputs and
the picker shows why a method is unavailable. Existing versions, results,
membership lists and authorized exports remain in place. Reading a page
uses the saved width and original ordinals within the supported profile.
Resource and access checks still apply. No table is silently truncated.

`queue` counts waiting work. Zero still allows immediate dispatch to a free
slot when the dataset has no writer. `buffer` is the DuckDB buffer limit
in MiB. The worker checks its actual setting before reading inputs. Look
for `table.quality.bufferMiB` after a general import and `duckdbBufferMiB`
in a run environment. The separate process, scratch and service limits
still apply. Very low allowances can make even a small calculation fail.

Run `python3 tests/contract/reduced_limits.py "$exe"` with a built executable
to rehearse the laptop example, successive reductions and a fresh replay.

The [analysis preview](../api.md#reading-the-analysis-budget) gives the
per-worker memory, query buffer, scratch and time limits before a fit.
Test exact and general workers across small and laptop libraries with
`python3 tests/contract/allocation.py "$exe"`. On a host with at least
20 GiB of free scratch and reserve space, add `--profiles large` to
exercise the 1536 MiB allowance. Each test reopens the selected profile
before examining its preview and checks that scratch is cleared.

## Understand a refused write

Open **Settings → Storage**. Saved use counts the catalogue plus objects
attached to retained versions and analyses. Drafts and unlinked bytes reduce
what you can write next. Removing cache files can improve free disk while
leaving the saved percentage unchanged.

Every queued output has a separate allowance. Workers that cannot run
simultaneously reuse scratch after cleanup. The live estimate subtracts
only observed file allocations from that projection. A long import checks
free space as it streams. The service checks worker output during execution
and again on exit. Changes to SQLite pointers share a transaction with a
check of page growth and remaining disk. A change after the last check or
an I/O error can still prevent a commit. Keep other writers off the volume.

On Linux the service asks for data write-back after each 32 MiB of a
new staged object. A synchronization error aborts the write. The
[cache hint](https://man7.org/linux/man-pages/man2/posix_fadvise.2.html)
applies just to complete windows of this private file. The kernel may
ignore the hint. The final file and directory syncs, full digest and
catalogue transaction still apply. Include file cache and all helpers
when verifying the [memory ceiling](../evidence/performance.md#spill-memory-under-linux).

The standard profiles protect 8 MiB of the saved quota for controls.
A lower custom quota uses the smaller of 8 MiB or 1/128 of the quota,
rounded down to 4 KiB. Disk admission also keeps an 8 MiB control margin
above the profile's free-space floor and allows for an active journal.
These are margins in two independent calculations. They do not create
extra capacity.

* At 80% review future writes and outstanding reservations.
* At 95% new work triggers a check for eligible temporary files and then
  a fresh estimate. Check expiry, preview the cleanup and review exclusions.
* At the ordinary write limit, read existing results or request a permitted
  streaming export. Matching retries can reuse its manifest. Export metadata
  cannot use the last eighth of the protected control allowance. Cancel work
  or use the owner-only deletion preview to choose what to remove. Check the
  dependent records and make sure your backup is usable before confirming.
* If even control space is unavailable, stop new work. Check the underlying
  filesystem and restore sufficient space outside the library. Never edit
  catalogue files, ledgers or objects manually.

Use `python3 tests/contract/pressure.py path/to/litecompute` with a complete
installed runtime to exercise the transitions on disposable data. It uses
the offline policy review, verifies the rollback snapshots and checks
export and replay of unaffected results.

## Verify a numerical result

For a statistical calculation the coordinator checks the worker's
`core` digest before accepting the result. The original worker message
retains a distinction between an integer count (`2`) and a floating
estimate (`2.0`). Each floating value is encoded as its eight big-endian
IEEE 754 bytes, written as 16 lowercase hexadecimal digits under `f64`.
Positive and negative floating zero differ. Object keys are ordered by
Unicode code point. A literal object that could impersonate a floating
value, an out-of-range count or a mismatched digest stops the calculation
with `INVALID_WORKER_RESULT`. Preserve the input, version and recipe.
Verify the installation before retrying. Never edit a receipt to make it
match the current installation.

The API may display an integral estimate without the decimal point.
Hashing that display string loses type information. Use an original
export and a fresh offline replay, then inspect the first differing layer
and the numerical tolerances. The [two-study verifier](../../tests/performance/estimate_digest.py)
uses the known types of Assay and Factorial. It does not infer types for
arbitrary methods. A correct digest only checks consistency. The scientific
checks still require independent expectations.

## Keep the research separate

Inspect **Settings → Storage** for usage, retention and a cleanup preview.
Cancel unnecessary jobs before a large preparation. When capacity is low,
review temporary candidates or move to an appropriately sized private
volume. Do not delete objects or edit the catalogue manually. A withdrawn
source denies access to dependent versions and runs. An irreversible deletion
requires a fresh dependency preview and confirmation.

### Review activity and alerts

Open **Settings → Storage** and select **Refresh** to take a local snapshot.
The owner sees active slots, queue depth, disk headroom, restore age and
the following alerts. There are no external notifications.

| Alert | What to check |
| --- | --- |
| Low disk | Free bytes have dropped below the protected reserve. Stop writes and check the filesystem. |
| Replay difference | A saved verification reports a difference. Open the first changed layer. The separate method count includes every saved verification where the implementation changed. |
| Replay refused | A recent replay found inconsistent evidence or inputs. Obtain the original receipt and compare the digests before trying again. |
| Repeated failure | Two or more failed attempts remain in the catalogue or two background jobs failed in the current activity window. Review request codes and the capacity panel. |
| Backup overdue | Verify the clock and make a checked snapshot. This includes a missing or future backup time and a last backup over 24 hours ago. |

The rotating activity log holds up to 2,048 numeric entries in memory.
Each contains the completion time, elapsed milliseconds and two fixed
categories for the work and outcome. It omits names, record numbers,
arguments, credentials, requests and responses. Unknown errors use
`OTHER`. The last 12 issues, counts and timings cover this window only.
Entries expire at the configured diagnostic age or on process exit,
whichever happens first. The operator can reduce `logHours` through
the offline policy procedure. This service writes no activity transcript
to disk. The 10 MiB disk limit applies separately to recognized diagnostic
files. Required ledgers, saved research and interruption evidence have
independent retention.

### Check an interrupted library

After an unexpected shutdown, check **Settings → Storage**. The last
interruption summary counts queued, active and cancelling work, potential
provider sends, temporary work directories and staged writes observed at
startup. It contains no research identifiers. Review the actual status of
jobs, drafts and allowances before retrying. A missing summary cannot
establish that an earlier operation completed.

When an import stops during validation, the interrupted review cannot
publish a partial table. Reopen the saved draft and confirm the columns
and units again. Eligible owner reviews that were still queued can
resume on their own. A disabled reader, a revoked client or changed
limits can prevent this. See the [recovery tests](../evidence/disconnected.md#interrupt-a-running-import).

The exclusive opener checks references and hashes before cleanup. Worker
scratch is disposable. Unpublished objects and abandoned partial files
remain inaccessible for one hour from their last write before they are
eligible for cleanup. The service protects the names of unpublished
objects from before the move into storage until the writer releases
its reservation. This includes downloads awaiting inspection. A clock
jump cannot make those objects eligible for deletion. Once a write
commits, the catalogue references protect its contents.

Earlier builds could lose an unpublished file if its timestamp was
already an hour old at cleanup and the catalogue write had yet to
complete. If a library from an earlier build fails to open after a
clock change, preserve the stopped library and check the last verified
backup before attempting recovery.

The library keeps up to 128 recovery summaries for the configured
diagnostic window. A reference or commit failure closes admission. Preserve
the stopped library for inspection and use a verified restore if necessary.

Stop the service and use [backup, verification and rollback](../maintenance/release.md)
before upgrading, migrating or moving the library. An off-device backup
should be encrypted and tracked independently, including current suppression
and accounting controls. Restore to a new location and compare authorized
runs. A stale snapshot alone cannot safely establish current permissions.

## Remove the application

Stop the service, verify the backup and remove only your
unpacked application directory or disposable source build. Keep the library,
controls, reviewed exports and backups according to their own retention
obligations. Deleting a checkout containing `data/` also deletes the library.
No system service, global environment or scheduled task needs removal.
