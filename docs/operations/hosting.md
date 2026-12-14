# Single-service hosting rehearsal

**Status** — local synthetic trials only. No hosting integration is needed for
LiteCompute. The following procedure is for a future, separately authorized
operator. Live platform compatibility, deployment, backups and billing have
not been verified. Keep source integrations, automatic deploys and pull
request environments disconnected during development.

## Measure before considering a host

Use a dedicated Docker host with no research data. From the root of a
standalone checkout, review the [build context](../../.dockerignore) and run
`sh tests/maintenance/container.sh`. Acquisition needs access to the locked
public build sources. The script starts the application with networking
disabled, temporary test credentials and a unique resource name. It runs a
probe and the [failure and recovery harness](../../tests/performance/hosted.py).
The client joins the service's isolated network namespace. Record image,
source and library identity, timing, CPU, memory and disk, job errors,
interruptions, cancellation latency, restore point and replay comparison.
Keep diagnostic output private until it has been checked for disclosure.

Run the measurement on the Linux host that owns the Docker daemon.
The [service sampler](../../tests/performance/hosted.py) must see the
container's own PID and cgroup v2 path, matching the full container ID.
A different machine or an unobservable daemon cannot supply this proof.
The [recorded windows](../evidence/disconnected.md#sampling-service-lifetimes-during-a-replacement)
include the monitored seconds, sample count, longest gap and CPU used
before the first sample. Report their measured duration, including any
gaps, separately from update downtime and offline administration.
If volume allocation is inaccessible, report disk as unmeasured. Repeat
with a disposable test mount on an isolated machine before using those
numbers for capacity decisions.

[Four recovery trials](../evidence/disconnected.md#recovery-with-two-recorded-execution-environments)
at `3f331f1` used Linux arm64. In the same-format REST trial the coordinator
and workers used a time-weighted mean of 103.55 MB and a peak of 234.75 MB
in the service cgroup. They used 61.673 CPU-seconds in 66.833 sampled seconds.
Tracked storage averaged 65.12 MB. Sampled object storage reached 160.02 MB,
scratch 26.12 MB, staging 20.55 MB and the SQLite journal 57,344 bytes.
These peaks need not coincide. A verified backup contained 140,394,630
bytes. The migration trial peaked at 272.21 MB in its service cgroup.
A separate browser trial returned 23,435,692 bytes in response bodies
including both exports and replay. Browser memory ran outside the
service budget. The [cold-start series](../evidence/performance.md#startup-with-execution-reporting)
measured a 300-second idle interval, with 34.66 MB final RSS and 0.044%
of one core. None of these intervals represents a billing month. Recheck the exact candidate on the target kernel.

## Rebuild a container without network access

Use a local BuildKit builder in a dedicated checkout. Keep the checkout,
builder and caches private and stable during verification. The default
Docker build fetches dependencies. Before disconnecting, run the source
[installer](local.md#build-from-a-clean-checkout) in this checkout, acquire
the pinned layers with the default build, and prepare the target archives.
For example, on Linux amd64 with the default download and module caches
use the following commands after reviewing the commit.

```sh
revision=$(git rev-parse HEAD)
python3 -B packaging/install.py
docker build --build-arg REVISION="$revision" -t "lite-compute-dev:$revision" .
python3 -B packaging/offline.py linux-amd64 --acquire
```

On native Linux arm64 replace `linux-amd64` with `linux-arm64`. The
optional `--acquire` flag permits fetching missing locked runtime archives.
Omit it to require all inputs locally. The setup reads ten declared
modules from the [Go download cache](https://go.dev/ref/mod#module-cache)
and copies only the version and date from each metadata file. A second
archive holds four numerical inputs and their notices. Compare the
[exact SHA-256 values](../../offline) against a separately trusted commit.
Both tar files remain untracked. Only these exact basenames, their checksums
and the extraction script are accepted from that directory. Keep them out
of reports and distributions. If a download or proxy representation changes,
preserve the mismatch for review.

Disconnect the builder as well as the client. Keep the same source,
architecture, pinned base layers and checkout permissions.

```sh
revision=$(git rev-parse HEAD)
python3 -B packaging/offline.py linux-amd64 --check
docker buildx build --no-cache --network none --load --provenance=false \
    --build-arg OFFLINE=1 --build-arg REVISION="$revision" \
    -t "lite-compute-dev:offline-$revision" .
python3 -IB tests/maintenance/image_tree.py "lite-compute-dev:$revision" "lite-compute-dev:offline-$revision"
```

The [network setting](https://docs.docker.com/reference/cli/docker/buildx/build/#network)
applies to build commands. Resolving base images can still require a
registry on builders missing the pinned manifests. A missing local base
is a preparation failure. Reacquire it separately before another trial.
The [input mount](https://docs.docker.com/reference/dockerfile/#run---mounttypebind)
is read-only. Each stage checks its tar file before extraction. The
compiler uses a local file proxy and checks the modules. The Python stage
also verifies individual files, installed runtime and attributions.
A failed check never grants permission to fall back to an online build.

The [repeat check](../../tests/maintenance/rebuild_image.sh) runs after
the container rehearsal and native install on Linux. It requires the
second image to pass its worker probe. Compare [observed installed
files and image sizes](../evidence/rebuild.md#disconnected-container-builds)
separately from image signing and release provenance.

## Select one reviewed build

1. Establish a maintenance window and a recovery owner. Require the
   [independent decisions and verified backup](../maintenance/release.md).
   Keep the previous binary, source, image digest, schema, data snapshot,
   controls and independent checksums. Record the currently allowed host
   and volume identity separately. Stop if the restore was never tested.
2. Verify a protected, frozen ref at the exact reviewed commit. Require
   individual successful conclusions from **Source and offline package**,
   **Scientific and browser contracts**, **Numerical reference contracts**,
   **Distribution reference contracts**, **Disconnected container rehearsal**
   and **LiteCompute required** on that commit. Also verify the PR merge
   candidate if applicable. Require the expected GitHub Actions workflow
   and inspect its definition. Missing, cancelled, skipped, stale, neutral or
   failing checks block deployment. [Railway's GitHub integration](https://docs.railway.com/deployments/github-autodeploys)
   can start on branch pushes and its CI filter tolerates some incomplete
   results. Check all names independently and keep automatic triggers off.
3. Use only this repository as the [Dockerfile source root](https://docs.railway.com/builds/dockerfiles).
   Set the non-secret `REVISION` build argument to the reviewed full commit.
   Verify the image, dependency inventory, notices and provenance. Check
   the ref again immediately before a manually authorized deployment.
   A changed ref, default `development` build identity or unexpected image
   digest requires investigation.
4. Confirm the platform can enforce every boundary below, including a
   runtime-only secret injection path. An unavailable control blocks the
   hosted trial. Retain local operation while investigating.

## Enforce the runtime contract

* Use one Linux coordinator, no sidecar database or replicas. Provision a
  read-only root, unprivileged UID/GID 65532, no added capabilities, no
  privilege escalation, restricted outbound networking and a separate
  non-executable temporary filesystem. Match the rehearsal with one CPU,
  a 1 GiB cgroup memory ceiling and 72 tasks. Require readable cgroup v2
  limits for the entire service, including workers. Run `probe` on the exact
  executable in the target context before processing input. Refuse a failed
  containment, runtime integrity, worker, memory or task check.
* Attach a single private writable volume at `/data`, with no nested mounts.
  The mount must be visible at runtime, have an accepted durable filesystem
  and permit mode 0700 and non-root writes. Confirm at least 3 GiB usable
  before initialization. Test exclusive startup, rollback journal recovery,
  synced writes and restart on a disposable volume. If initial ownership
  needs preparation, use a separately reviewed one-time operation limited
  to the new empty mount. The service refuses root. [Volume limitations](https://docs.railway.com/volumes/reference)
  include UID-related failures, one volume, no replicas and a gap during
  replacement. Plan for downtime and verify capacity before every upgrade.
* Permit only private authenticated HTTPS access. Restrict peers at the
  network boundary. Configure the single exact DNS name in `LC_HOST` and
  the verified private peer IP in `LC_GATEWAY_IP`. The gateway must remove
  incoming forwarded headers and set one `X-Forwarded-Proto: https`.
  Preserve the original Host, Origin, cookies, request body, content type,
  `Prefer: respond-async`, `X-CSRF-Token`, `If-Match`, `Idempotency-Key`,
  `Submission-Id`, `X-Content-SHA256` and `X-Parent-Version`. Preserve
  response cookies, status and entity tags. Check that a schema submission
  returns HTTP 202 through the gateway and its job can be polled.
  Reject direct connections, unexpected hosts, origin mismatches and
  redirects. If the trusted peer cannot be pinned, stop. The hosted listener
  uses `0.0.0.0` and the injected `PORT`. Local startup stays on loopback.
* Create a fresh random 128-bit library identity, uppercase unpadded
  base32 (26 characters), and retain it independently as `LC_LIBRARY_ID`.
  Every subsequent startup must match this identity. Issue a separate
  high-entropy owner credential using at least 32 random bytes. Supply
  only the lowercase SHA-256 of the exact presented text as `LC_OWNER_SHA256`
  to the runtime. Protect the verifier as sensitive. No console pairing
  code is issued in hosted mode. Rotate on suspected disclosure and stop
  existing sessions. Use a separate administrator for access control.
* [Sealed variables](https://docs.railway.com/variables) can reach builds.
  Keep secrets out of image and build inputs, CI, previews and repository
  files. Never place user provider credentials in deployment variables.
  A host administrator can read memory, files and requests. Verify that
  proxy, application and platform logging exclude headers, queries, bodies,
  credentials and source data. Leave public data access disabled.
* Start a verified **new** library once with `/app/litecompute serve --hosted --init`
  in an isolated window. Remove `--init` before admitting traffic. Existing
  installations always start with `/app/litecompute serve --hosted`.
  An unexpected empty path, wrong ID, failed migration or mount error is
  an incident. Never create a replacement library to bypass it.

## Admit traffic and operate

Set the platform [health check](https://docs.railway.com/deployments/healthchecks)
to `/readyz`. The additional probe hostname `healthcheck.railway.app` is
permitted only there. Require HTTP 200 after storage and runner checks.
A 503 or no listener blocks admission. The documented default deployment
timeout is 300 seconds. `/healthz` is a separate liveness signal. Platform
deployment probes do not establish ongoing availability. Arrange independently
authorized availability checks if required.

Before opening access, test unauthenticated denial, hostile Host and Origin,
owner pairing, expiration, revocation, sample import and exact replay.
Confirm `environment.build` on the saved run, binary digest, active schema,
source and typed hashes, ledger, storage and disabled integrations. Check
readiness after a controlled interruption and a replacement. Verify earlier
receipts and withdrawal decisions. Record the unavailable interval from the
last successful request to the first verified response.

The small profile permits one heavy task and four queued tasks. It reserves
512 MiB of free disk and limits saved data to 1 GiB. Include materialization,
scratch, staging, journal and migration headroom in admission. Check
**Settings → Storage**. At 80% use, plan an export or capacity review.
At 95%, new reservations can reclaim eligible disposable files. At the
limit, stop adding data. Review the cleanup preview before manual action.
Protect saved research and current quota, access and deletion records. The
maximum eligible cache is 16 MiB or six hours. Redacted application
diagnostics may occupy at most 10 MiB for up to 72 hours. Either age or
size can trigger expiry. Respect shorter source restrictions. Public metadata
caching is currently off.

## Back up, roll back or stop

Schedule approved [volume backups](https://docs.railway.com/volumes/backups)
explicitly. Daily snapshots currently retain six days. Platform recovery is
limited to its project and environment. Preserve a separate encrypted copy,
fresh controls and independently held checksums. Test restoration to an
isolated destination and apply stricter rights and expiry requirements.
A volume wipe can destroy the recovery path.

On unexpected behavior, deny new access, drain or cancel work, disconnect
providers, preserve the failing state privately and stop the service.
Follow [the restore procedure](../maintenance/release.md#restore-a-prior-version)
with the previous image and its compatible state. Reconcile later data,
revocations, deletions and provider usage before reopening. Check identity,
hashes and read access, rehearse fresh replay and record downtime. For
shutdown, keep traffic blocked, revoke credentials, disable any remaining
triggers and keep the verified recovery copy under the retention policy.
Volume disposal and cancellation of paid resources need separate approval.
A stopped process can still leave billable storage.

## Gross monthly estimate in USD

The published [plans](https://docs.railway.com/pricing/plans),
[usage prices](https://docs.railway.com/pricing) and
[backup terms](https://docs.railway.com/volumes/backups) were checked on
14 December 2026. Use the service rates for this single container.
The separate virtual machine rates do not apply to this estimate. Recheck
prices and eligibility before any spending decision. Use decimal GB for
this calculation. Multiply mean RAM GB by 10,
mean vCPU by 20, mean live plus **incremental** backup GB by 0.15 and
monthly outbound GB by 0.05. Add the four amounts before rounding.

| Illustrative 30 days | RAM GB | vCPU | Live GB | Incremental GB | Outbound GB | Gross USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary | 0.20 | 0.02 | 1.20 | 0.80 | 2 | 2.80 |
| One intensive day | 0.22 | 0.03 | 1.30 | 0.90 | 5 | 3.38 |

The intensive scenario substitutes a day at 0.80 GB mean RAM and 0.32
vCPU, adds 3 GB of outgoing transfers and assumes higher disk use.
These are planning inputs. There are no hosted measurements. The estimates
do not apply shared credits, allocate a subscription fee, include taxes,
independent backup services or promise a cap. Throttling incoming files
does not bound downloads. At 23,435,692 response bytes per browser
trial, 85 repeats would transfer about 1.99 GB before headers. This
calculation illustrates the egress assumption only. Real export traffic
and incremental storage require separate measurements.

Run `python3 -B examples/usage.py` to reproduce both scenarios. For a custom
period, provide just the five values to the offline calculator.

```sh
printf '%s\n' '{"ram":0.20,"cpu":0.02,"disk":1.2,"backups":0.8,"outbound":2}' |
  python3 -B examples/usage.py --stdin
```

For reconciliation, record start and end, busy and idle durations, peak and
time-weighted cgroup memory, total service CPU-seconds divided by period
seconds, mean billed volume use including temporary files, mean exclusive
snapshot storage and actual outbound GB. Note gaps and compare with the
same billing interval when authorized. Avoid counting snapshots twice.
