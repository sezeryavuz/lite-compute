# Research client evidence

These are synthetic development checks. They confer no scientific or
security approval. The [connection guide](../connect.md) covers setup,
disclosure and removal.

## What ran

* At `28745bc` on macOS arm64, use
  `python3 -B tests/maintenance/client_workflow.py ./litecompute` after the
  [regular install](../../README.md#run-your-first-study). The test starts
  an empty library and issues short-lived scoped grants. Each study runs
  from a private directory with only the two example files, a public
  executable path and its temporary client environment.
* REST, CLI and MCP imported the same 42 bytes in distinct datasets. Each
  rejected an ineligible analysis, checked 7 → 6 → 5 and the independent
  2 m/s slope, reviewed diagnostics, created a receipt and matched the
  replay hashes. Each cancelled a 40,000-row job. A separate preparation
  case compared preview and saved digests after recoding and conversion.
  The tests also cover request and byte exhaustion, a duplicate submission,
  denied reads, invalid budgets, revocation, expiry and version mismatch.
* The Linux arm64 guest had loopback only and no swap. The single-service
  Docker image at `69fa7cf` was built from pinned offline inputs. The first
  HTTPS cancellation test failed because a Python caller used system trust
  instead of the injected test root. The correction at `28745bc` changed
  the example and test only. With the same image, a separate non-root
  client container rejected an untrusted certificate before completing
  all three studies through the temporary TLS gateway. No live host or
  external provider was involved.

On a dedicated Linux Docker host with the [specified isolation](disconnected.md)
and a locally built image, repeat the HTTPS check from the checkout.

```sh
python3 -B tests/performance/client_host.py "lite-compute-dev:$(git rev-parse HEAD)"
```

The [quality job](../../tests/maintenance/quality.sh) runs the local examples.
The [container job](../../tests/maintenance/container.sh) runs the HTTPS
rehearsal alongside the existing recovery checks. Use `go test -race ./internal/api ./internal/client`
after [development setup](../maintenance/implementation.md) for concurrent
allowances, transport limits, redirection, malformed frames and unexpected origins.

## Client coverage

The model-free harness tested initialization, tool listing, real calls
and no-cache replay at MCP `2025-11-25`. It negotiated `2025-06-18` for
an expired-grant check and rejected an incompatible offer. No account,
subscription or model call is needed.

In isolated temporary configurations with networking denied, Codex CLI
0.177.4 read the configuration and its app server reported the 10 default
tools and 18 tools with writes enabled. Claude Code 2.1.341 reported the
stdio connection healthy in both configurations. These used a synthetic
credential and the development build of the client at `d1b9221`. They
test registration and transport only. Actual authorized tool calls were
made by the separate Python harness. End-to-end model behavior and direct
remote MCP remain unverified.

## Single-run costs

Measurements for `28745bc` include process start and transport setup.
These are individual observations, with no percentile or speed claim.

| Measurement | macOS arm64 loopback | Linux arm64 isolated HTTPS |
| --- | ---: | ---: |
| REST study, ms | 608 | 678 |
| CLI study, ms | 1,008 | 603 |
| MCP study, ms | 644 | 583 |
| Stdio launch, initialize and list, ms | 19.3 | 8.3 |
| Adapter RSS after list, bytes | 21,889,024 | 19,730,432 |
| Adapter RSS after calls, bytes | 23,134,208 | 23,945,216 |

On macOS the service was at 34,799,616 resident bytes just before and
after the adapter launch. The additional process ran on the client only.
Closing it leaves no adapter process. The macOS executable grew from
13,440,546 bytes at `75de669` to 13,556,242 bytes. No numerical dependency
changed. The Linux image at `69fa7cf` was 284,658,939 bytes uncompressed.

Over the Linux service measurement window of 6.447 seconds, readiness
took 0.866 seconds. The service cgroup including workers averaged
30,551,049 bytes and 0.32122 vCPU and peaked at 105,197,568 bytes.
Peak tracked disk use was 749,568 bytes including 8,192 bytes of sampled
scratch at its maximum. The client and test gateway were outside this
cgroup. Sampling can miss short disk peaks. See the
[hosting assumptions](../operations/hosting.md#gross-monthly-estimate-in-usd)
for monthly planning. These short trials do not predict monthly traffic.
