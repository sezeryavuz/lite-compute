# Release operations · v1

**Inputs** are a reviewed source commit, approved locks, synthetic tests and
two disposable build roots. **Writes** are limited to isolated unsigned
candidate output, test volumes and sanitized evidence. Never import release
keys or grant a test job publication authority.

## Review before building

* Record the exact commit and tree, method and format versions, migration and
  rollback notes, removed capabilities and residual risks. Check open issues
  and independent scientific and security decisions against that digest.
* Review the dependency diff and attribution. Resolve critical issues, changed
  terms and transitive or bundled library changes independently. Use
  `sh tests/maintenance/dependencies.sh` after [setup](implementation.md).
  This checks Go reachability and PyPI wheel advisories. It does not establish
  absence of other vulnerabilities. Review OS, compiler, interpreter, image
  and embedded native dependencies separately.
* Use `sh tests/maintenance/quality.sh` and `sh tests/maintenance/studies.sh`
  in both clean checkouts. Compare the two SHA256SUMS files for the same
  target. Compare archive members and inputs before accepting differences.
  Inspect the SPDX inventory, licenses, sizes and unsigned provenance.
  From the trusted source revision, [verify each candidate](../operations/local.md#check-a-transferred-candidate-before-extraction)
  with the digest of the other build's checksum list. Record both digests.
  The automated packaging check uses its own list to test consistency
  and [damages disposable copies](../../tests/maintenance/candidate.py)
  to test refusals before any archive is unpacked.
  Keep release artifacts out of Git and untrusted CI storage.
  The quality script includes a [second offline build](../evidence/rebuild.md)
  and an intentional rejection of a mismatched executable. Repeat on
  independent hosts before release. A matching build ID is insufficient.
* Check the [altered input tests](../evidence/rebuild.md#installed-files)
  in `sh tests/maintenance/package.sh` after `make bundle`. The tests use
  disposable copies to change notices, locks, worker code and runtime
  files. Confirm that a failed build leaves no new candidate and a
  conflicting repeat preserves the first output. Build on a trusted local
  filesystem with no concurrent writers. A probe failure blocks that target.
* On a dedicated Docker host, run `sh tests/maintenance/container.sh`.
  Test prior-version input, denial, cancellation, failure during writes,
  repeated startup, replacement, rollback, withdrawal and replay from
  separately retained controls. Repeat native cold, browser and workload
  measurements on the named hardware in [the evidence register](../acceptance.md).
* **Stop** on missing, skipped or inconsistent mandatory results, unexplained
  numerical differences, broken restoration, weak confinement, rights gaps,
  an unverifiable commit or missing approval. Preserve the failed artifacts
  offline with access controls. **Handoff** the two build reports, checksums,
  logs stripped of private data, failure register and exact human decisions.

## Independent decisions

Only a human release maintainer can decide to proceed after separate qualified
method, security and rights reviews. A later protected signed version tag on
the reviewed commit can run read-only verification. A valid signature alone
does not identify an authorized release signer. Check identity separately.
Before any official distribution, use a separately reviewed, human-approved
signing environment and temporary minimum permissions. Sign checksums and
provenance and verify those signatures offline. Keep publication and any
deployment separate. No automated merge or release is defined here.

See [host prerequisites and the manual deployment procedure](../operations/hosting.md)
before considering any external rollout.

## Update a stopped local installation

1. Verify the intended binary and migration path. Close access, drain the
   queue, disconnect providers and stop the existing service.
2. As the private library owner, run `"$old" backup --data "$library" --out "$snapshot"`.
   Record the returned index digest in an independently trusted location.
   Verify the full snapshot using a trusted binary with this command.

   ```sh
   "$new" verify-backup --from "$snapshot" --sha256 "$indexDigest"
   ```

   Run `"$old" controls --data "$library" --out "$controls"` and protect its
   digest independently. Use fresh destinations outside the library.
3. Verify storage headroom and rehearse restoration with the prior binary.
   For a format 1 library, follow the migration below. Start the reviewed
   binary on the existing library without initialization. Check the
   library identity and readiness privately.
4. Read old receipts and replay permitted synthetic checks. Verify withdrawals,
   storage, ledger and provider disconnection. Reopen only after verification.

### Catalogue staging and interruptions

The service and snapshot connections check their [SQLite settings](https://www.sqlite.org/pragma.html)
before reading saved rows. Foreign key enforcement, full synchronization,
rollback journal deletion, secure deletion and in-memory temporary tables
are required. The busy timeout is two seconds. Trusted schema is off.
SQLite's [temporary file rules](https://www.sqlite.org/tempfiles.html)
distinguish temporary tables from rollback journals.

The backup operation drains work, checks capacity, makes the initial
catalogue copy under private scratch, filters out drafts and export
records, then checks capacity again before writing the compacted copy
to the new destination. Only referenced scientific objects are copied.
Place outputs outside the source library or snapshot, in directories
that only the operator can change. Use separate paths for the snapshot
and the independent controls. Do not traverse bind aliases or replace
directories while an operation runs. The service resolves parent links
and checks directory identities before creating a destination.

Reserve enough room on the actual output filesystem. Allow for complete
allocation blocks for each object, the configured free-space minimum and
8 MiB of additional headroom. Restoring also allows two more catalogue
copies and three times the canonical controls size for reconciliation and
journaling. Keep room inside the saved quota for the backup event.
Private copies recheck free space at least every MiB and after syncing.
A concurrent writer can still exhaust a shared volume between checks.
See the [measured reserve boundaries](../evidence/reserve.md).

Treat every partial destination as private. Keep a failed backup separate
and choose a fresh path for a retry. The source library reclaims its
abandoned scratch only after the next integrity check.

If `RESTORING` exists in a target directory, preserve the partial state.
Leave the marker in place and start again in a fresh empty destination.
Recheck the independent controls, withdrawals and result hashes even if
the process stopped after removing the marker. See the [forced-stop
tests](../../tests/contract/snapshot_cuts.py).

## Migrate a format 1 library

Format 2 records private row membership alongside version and run objects.
The earlier reader cannot verify the extra relationship. It must use the
original format 1 snapshot for rollback. New libraries start at format 2.
A service start never changes a format 1 library.

After completing the backup and restore drill above, choose another
fresh, private destination outside the library. Allow room for a second
snapshot, temporary catalogue copies, the rollback journal and the
protected reserve. Use a stopped service and the new binary.

```sh
"$new" migrate --data "$library" --out "$migrationSnapshot"
```

The command takes the instance lock, checks the old checksum and drain,
creates and verifies a pre-migration snapshot, then records the ordered
SQL checksums and schema marker in one transaction. Preserve the returned
`snapshot` digest independently. Both builds can verify these backup bytes.
The command reports `applied: false` if the library is already current.
It retains old results, permissions, limits and usage. Older runs without
record lists remain inspectable. Fresh eligible runs save their lists.

On interruption, preserve the library and any partial snapshot. Check
format and integrity with the reviewed executable. A retry with a new
snapshot path either upgrades format 1 or verifies format 2. A failed
checksum, disagreement with the migration history or unknown format
requires offline investigation. Never edit the marker or delete history.
The interruption suite exercises eight cut points on the migration and
verifies repeated startup and policy retention.

## Restore a prior version

1. Stop writes and drain. Preserve the failed directory. Reconcile any later
   authorized writes and obtain current independent revocations and accounting.
   Do not restore stale controls. If the provider ledger changed after
   the backup, regenerate controls from the stopped, intact current
   library using the updated binary before rolling back. Verify that
   any [longer provider pause](../operations/providers.md#credentials-and-recovery)
   survives in the recovered provider settings. If the latest window
   cannot be established, keep provider access disabled.
2. Verify the previous binary, backup and separately stored digests. Choose
   a fresh private location on a volume with sufficient space.
3. Use the matching prior binary to restore the paired snapshot.

```sh
"$old" restore --data "$fresh" --from "$snapshot" --sha256 "$indexDigest" \
  --controls "$controls" --controls-sha256 "$controlDigest"
```

4. Start on `"$fresh"` without initialization. Verify checksums, original
   run IDs, authorization, withdrawal and fresh replay before reopening. Keep
   the failed state until incident review permits disposal.

Verification expects exactly the three entries `catalog.sqlite`, `index.json`
and `objects/`, with only the listed content. Keep independent checksums
and controls outside this directory. The verification command prints the
number of checked payload bytes and does not execute the catalogue.
Use a private filesystem. Encrypt backups before independent storage.
Rotate encrypted off-device copies within 30 days or sooner under stricter
rights. Revocations and deletion records can outlive individual backups.
Old copies, file system snapshots and storage media can delay physical
erasure. An operator cannot recall exports that have already left the system.

Rehearse safely with `python3 tests/contract/recovery.py "$exe"`. The development
formats have no published predecessor. Repeat these checks against the
actual previous release before distributing an upgrade.

To check the transition from the earlier development format at
`ea834f9`, install that reviewed revision and the candidate in separate
directories. With their absolute executable paths run
`python3 -B tests/contract/upgrade.py "$old" "$exe"`. The test creates
only disposable synthetic data. It checks byte-identical prior exports,
an environment-only difference on the exact study, a changed typed
reader, a second replay and rollback with the prior binary, its matching
snapshot and an independent withdrawal. Use the
backup procedure above for real data.

### Check an update that keeps the storage format

For a reproducible example, use `ba396c7` as `old` and `6b939a1` as
`new`. Set each variable to its absolute executable path. Both read
format 2. The [paired trial](../evidence/disconnected.md#replacing-a-build-without-changing-the-study-recipes)
checks both the result and the recorded changes to the computation.

```sh
python3 -B tests/contract/implementation_upgrade.py "$old" "$new"
python3 -B tests/contract/level_restore_upgrade.py "$old" "$new"
```

A rollback can recover a result with a known scientific error. In this
example the earlier build counted two events among four, grouping
positive and negative zero separately. Keep that snapshot isolated.
Use the corrected build to inspect a restored copy and confirm the
review warning before reusing any result. Rerun from the original
version, check four events among four and retain the earlier record
for comparison. A matched storage format alone cannot establish
scientific compatibility.

## Interrupt commits locally

After acquiring the check tools on a disposable checkout, run

```sh
. tests/maintenance/env.sh
python3 -B tests/maintenance/fault_binary.py "$exe"
python3 -B tests/contract/damage.py "$exe"
python3 -B tests/contract/upload_crash.py "$exe"
```

The first script uses a Go build overlay for a temporary executable and
kills just its coordinator with SIGKILL at named writes and either side
of commit. No crash controls are present in the installed executable.
Each write trial begins with a separate copy of a closed synthetic library.
Backup interruptions use fresh destinations and check the same source
between attempts. The stock build reopens the library. An independent reader checks SQLite pages,
foreign keys, linked payloads, hashes, successful job and run pointers,
scratch reclamation and a one-hour hold for uncommitted staging files.
The test backdates only its disposable partial file for the cleanup check.
Look for a whole old or new state.
A request with an uncertain response cannot silently start new work.
For an asynchronous review, interrupt the enqueue, worker admission, new
materialization, rejection and success transitions. Check that only an
intact queued owner review may restart. A failed interpretation must have
no approved table or materialized object.
The separate damage test removes or redirects links in a copy and
requires startup refusal before reclamation. Never run on a real library.
The upload test starts a disposable, unmodified coordinator. It stops
that child after observing 33 or 65 MiB of a declared 66 MiB upload.
Neither partial file may appear as a draft. The original request key
must report an uncertain result. Verify the staged prefix digest, its
grace period and expiry, the earlier Motion export and no-cache replay,
then a complete upload under a new key. Finally audit the catalogue and
all object hashes with a separate reader.

A process exit leaves the kernel and disk powered. Test actual device
durability independently on the intended storage.
