# Choose where a study runs

LiteCompute uses the same control executable, REST resources, worker
locks, recipes and method versions in each installation. Install only
the pieces you need. Local studies need no external account.

| Installation | Where the work runs | Access from the operator machine | Start or remove |
| --- | --- | --- | --- |
| Native macOS arm64 or Linux amd64/arm64 | Local processes with the platform sandbox | Loopback and one-use pairing | [Local instructions](local.md). Stop the process and retain the private library separately from the program. |
| Self-managed Linux Docker | One non-root container, read-only image, private volume, external resource and network controls | Trusted HTTPS gateway at a fixed private peer | [Strict hosted setup](hosting.md#enforce-the-runtime-contract). Stop the container and remove its gateway route. Keep the volume. |
| Managed Linux container, including Railway | Same image, one non-root coordinator with inherited kernel restrictions | TLS 1.3 with both certificates verified, then owner authentication or a scoped grant | Use the procedure below. Close the TCP route before stopping the writer. |

Each client can run on another supported computer. For native use, start
`./litecompute mcp --profile local` with the printed loopback URL. For
Docker behind an authenticated gateway, use `./litecompute mcp --profile hosted`
with the trusted HTTPS URL. For a managed installation, use the hosted
command with the paired directory below. Supply only a short-lived
`LITECOMPUTE_TOKEN` to the adapter through the [client procedure](../connect.md).
The adapter uses private pipes. Direct HTTP MCP and provider access stay
off in managed mode. Tests use protocol clients without a model.

## Verify the host

Keep the [review and build checks](hosting.md#select-one-reviewed-build)
for every container. Run `sh tests/maintenance/container.sh` on a clean
Linux Docker host with OpenSSL 3. The [managed trial](../../tests/maintenance/managed_container.py)
also needs a root-owned Docker volume with 3 GiB free. It disables external
networking, rejects a second setup and direct child startup, checks the
paired API, then starts a replacement after a separate restore. It removes
its own disposable resources. Check these capabilities again on the actual
target. Passing a local test cannot certify another kernel.

| Constraint | Managed requirement and check |
| --- | --- |
| Writable container layer and no runtime privilege flag | Require UID and GID 65532 with no granted capabilities. Set no-new-privileges on the launching thread and re-execute under Landlock and seccomp before opening the library. Require rules for truncation, renames and TCP connections (Landlock ABI 4 or later). Only the library tree permits file writes during service. Execution is confined to the image program and loader trees. A write probe in the image's writable temporary directory must fail. |
| No isolated temporary mount | Use the library's reserved scratch space. Disallow execution from it. Deny outbound connects, datagram sends and io_uring. Each worker applies its own narrower restrictions and startup probes. |
| Loose container task limit | Require finite cgroup v2 limits. One CPU at most, 512 MiB to 1 GiB RAM including workers, at least 24 tasks. Set and verify a hard 72-task limit on the unprivileged real UID, in addition to the container limit. Use a dedicated identity. The smaller allowance wins. |
| Root-owned mounted disk | Prepare only new directories on a verified empty durable filesystem. Refuse nested mounts, unsafe ownership, a second writer, an unexpected library or missing data. |
| Mutable routing addresses | Require exact host, port, SNI and pinned peer certificates. Reject forwarded identity headers. The plaintext health listener accepts only a readiness check. |

Use one volume and one replica. Allow space for the small profile's
1 GiB saved limit, working files, journal, 512 MiB reserve and recovery
copies. Check free space before every drill. A small synthetic trial can
use a 6 GB volume. Set one CPU and 1 GB RAM and verify the effective
limits inside the container. If any requirement fails, stop and inspect
the deployment. Do not switch to local mode.

## Prepare a new private service

1. Use a reviewed commit with successful checks. Record the immutable
   revision, image and volume IDs privately. For Railway, keep GitHub
   automation and previews off. Select a dedicated service with no public
   HTTP domain. Configure one [TCP proxy](https://docs.railway.com/networking/tcp-proxy)
   to port 9443. The TCP address is reachable from the internet. The
   application requires a paired certificate before accepting HTTP.
   Keep the health port private. Set `LC_HOST` to the assigned lowercase
   DNS name without a scheme and `LC_PUBLIC_PORT` to its external port.
2. Attach a new [volume](https://docs.railway.com/volumes) at `/data`.
   Confirm its identity and emptiness independently. Set `LC_LIBRARY_ID`
   to a fresh 128-bit random identity in uppercase unpadded base32. Keep
   all three settings across replacements. Disable retries during setup.
3. Build the [separate installer](../../cmd/prepare-volume/Dockerfile)
   with only `cmd/prepare-volume` as its context. Run it once on the
   mounted empty disk before starting any server. Use the default command
   with no network route to a listener and no HTTP check. It checks for
   an empty root (an empty `lost+found` is fine), creates private trees
   and a single-use initialization marker, generates a server key on
   disk and exits. It never changes ownership of existing files. A failure
   requires inspection. Do not rerun it on an initialized disk.
4. Obtain the public certificate from the authenticated installer log.
   Pass just the base64 field from `Public certificate` on standard input
   to `python3 -B examples/pair_host.py "$new_private_directory"` on a
   trusted client with OpenSSL 3. Choose a new directory on encrypted
   storage outside the build context. The command creates a 90-day
   client certificate and a separate random owner credential. Move
   `owner-once` to a password manager and remove the handoff copy.
   The credential remains valid until rotated. Never give it to an agent.
5. Only the two fields of `deployment.json` go to service settings.
   `LC_CLIENT_CERT` is public and `LC_OWNER_BOX` contains the SHA-256
   verifier encrypted to the volume key with RSA-OAEP and SHA-256.
   Keep private keys and plaintext out of build variables, arguments
   and logs. A service administrator with access to files or runtime
   memory can read data and impersonate the service.
6. Replace the installer with the application built from the same
   commit's [root Dockerfile](../../Dockerfile) and allowed inputs. Pass
   the full commit as `REVISION`. Use `/app/litecompute managed` as the
   start command (Docker arguments `managed`). Configure `PORT` or
   use the platform's injected port, distinct from 9443. Check
   [readiness](https://docs.railway.com/deployments/healthchecks)
   at `/readyz` after startup. The platform probe host and configured
   authority are allowed. The service checks the runtime and workers,
   consumes the marker only on first initialization and binds the same
   library on later starts. Compare its reported revision and executable
   digest with a receipt and the approved build.

## Connect and verify

Set these two non-secret values for the client process. Replace the
example origin and directory. Use a dedicated browser profile on a
trusted single-user computer.

```sh
export LITECOMPUTE_URL=https://study.example.test:9443
export LITECOMPUTE_MTLS_DIR="$new_private_directory/transport"
./litecompute tunnel
```

Open only the printed ephemeral loopback URL. The tunnel verifies the
server, supplies its paired transport certificate and checks the local
origin. Sign in separately. Stop it with Control-C. Do not forward the
loopback port. With a dataset-scoped grant in a separate process use
`printf '%s\n' '{}' | ./litecompute client --profile hosted discover`
or `./litecompute mcp --profile hosted`. Both use the HTTPS URL directly.

For acceptance on an empty synthetic library, before removing the owner
handoff, run the following from the reviewed checkout. Keep the output
and test state private. Use `clients` after `create`. Run `resume` after
the replacement described below. Do not use a research library.

```sh
python3 -B tests/maintenance/managed_study.py create "$binary" \
  "$LITECOMPUTE_URL" "$new_private_directory" "$(git rev-parse HEAD)"
```

Check the 29 active method versions, the two Motion slopes (2 and 2.2 m/s
from five complete pairs), typed assay preparation and Welch B minus A
(2 mg/L, 5 degrees of freedom, small-sample warning). Inspect access
refusal, cancellation, expiry, export, reconnection and replay. Compare
[expected values](../../tests/science/reference.tsv) using the existing
tolerances. Machine, build, library and job identifiers can differ.
Keep old receipts. Tukey–Kramer and Games–Howell remain unavailable.

## Restart and recover

* Stop admissions, drain and stop the sole writer before replacement.
  Use `managed check-restore` for an offline snapshot and controls check,
  or `managed verify-start` on a replacement with a health contract. A
  separate process restores to a new private directory on the volume
  and checks the bound library, version and run hashes and stored objects.
  It removes the scratch copy after success. Failure blocks startup.
  Resume normal `managed` starts after the exercise.
* This check does not protect against disk loss. Before admitting real
  work, approve the science, data permissions, security and backup policy
  separately. Retain a verified encrypted backup off the live disk, its
  independent controls, certificate inventory and recovery instructions.
  [Roll back](../maintenance/release.md#restore-a-prior-version) with the
  previous compatible image and verified data. Never initialize over
  an unknown disk or downgrade the live catalogue in place.
* Rotate the client and owner together by pairing again from the verified
  server certificate, replacing both deployment fields and restarting.
  Check that old sessions and keys fail. Schedule server certificate
  replacement before one year. Use a reviewed offline key replacement
  and re-pair every client. The empty-volume installer cannot renew a key.
* On retirement revoke grants, stop the adapter and tunnel, close routing,
  stop the service and retain the recovery material under policy. Remove
  only confirmed disposable resources. Account for idle disk and backups
  in [cost estimates](hosting.md#gross-monthly-estimate-in-usd).
