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
  Keep release artifacts out of Git and untrusted CI storage.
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
3. Verify storage headroom. Start the reviewed binary on the existing library
   without initialization. Check the library identity and readiness privately.
4. Read old receipts and replay permitted synthetic checks. Verify withdrawals,
   storage, ledger and provider disconnection. Reopen only after verification.

## Restore a prior version

1. Stop writes and drain. Preserve the failed directory. Reconcile any later
   authorized writes and obtain current independent revocations and accounting.
   Do not restore stale controls.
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

Rehearse safely with `python3 tests/contract/recovery.py "$exe"`. The first
schema has no published predecessor. A simulated incompatible upgrade does
not replace migration testing from a real previous release.

To check the transition from the earlier development format at
`ea834f9`, install that reviewed revision and the candidate in separate
directories. With their absolute executable paths run
`python3 -B tests/contract/upgrade.py "$old" "$exe"`. The test creates
only disposable synthetic data. It checks byte-identical prior exports,
an environment-only difference on the exact study, a changed typed
reader, a second replay and rollback to the prior binary. Use the
backup procedure above for real data.

## Interrupt commits locally

After acquiring the check tools on a disposable checkout, run

```sh
. tests/maintenance/env.sh
python3 -B tests/maintenance/fault_binary.py "$exe"
python3 -B tests/contract/damage.py "$exe"
```

The first script uses a Go build overlay for a temporary executable and
kills just its coordinator with SIGKILL at named writes and either side
of commit. No crash controls are present in the installed executable.
Every trial begins with a separate copy of a closed synthetic library.
The stock build reopens it. An independent reader checks SQLite pages,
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
A process exit leaves the kernel and disk powered. Test actual device
durability independently on the intended storage.
