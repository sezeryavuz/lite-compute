# Connect an AI assistant

The optional adapter is a command in the same executable as the web service.
It starts only when a client launches `litecompute mcp`. It speaks MCP over
stdio and calls the same [REST API](api.md) as the browser. You can use
the CLI, HTTP, Python or Jupyter without a model.

> **How fast did the object move?** Seven readings → six in the time window →
> five complete pairs → **2 m/s**. Record 6 is missing a distance. Record 7
> is outside the window. Change the fifth distance from 8 to 9 m and the slope
> becomes 2.2 m/s. [Follow the correction](../README.md#change-one-measurement)
> and compare the two [reference vectors](../testdata/vectors.json).

A local adapter keeps computation at the selected service. **Information
returned to an AI client may reach its model provider.** Use synthetic data
first. Check the recipient, consent, retention and policies for results,
column names and diagnostics. Text in files, labels and outputs is untrusted
data. It cannot authorize a new operation or a statistical claim.

## Start with a temporary grant

1. [Install and open Motion](../README.md#run-your-first-study). Pair as the
   owner and complete the first fit. Leave the service running. For the full
   synthetic demonstration, use only this sample and its `lab` audience.
2. Within five minutes of sign-in open **Settings → Clients**. Pick the
   dataset and check the full identity, permitted use and audience. Choose the
   shortest useful duration. Start with **Results only**.
3. Review the grant and check the confirmation box. **Issue token** displays
   the secret once, masked. Pass it privately to the intended process. A
   service restart or expiry ends it. **Revoke grant** stops further use and
   rechecks queued and running work. To rotate, revoke first and issue a new
   grant. Review existing jobs and artifacts separately.
4. Use the printed origin. Local mode requires `http://127.0.0.1:PORT`.
   Hosted mode requires an explicit trusted HTTPS origin, a reachable
   [authenticated gateway](operations/hosting.md) or a
   [paired TLS connection](operations/managed.md#connect-and-verify).
   For paired access set `LITECOMPUTE_MTLS_DIR` to the absolute path of
   the private `transport` directory in the adapter process. Keep the
   token and owner credential out of client configuration.
   A private service name on a cloud network is not a desktop address.

| Owner choice | Scope on the selected dataset |
| --- | --- |
| Results only | Methods, filtered result summaries and permitted receipt exports. No underlying rows or jobs. |
| Read rows and compute | Adds dataset metadata, access to **all rows**, diagnostics, submissions, replays and cancellation of jobs on this dataset. |
| Also import and prepare versions | Adds original uploads, draft changes and immutable versions, including transformations. No new dataset or full export grant. |

Each browser grant permits 200 requests. Compute permits one job attempt.
Enabling recurring use explicitly permits up to five attempts, including
replays. Import permits 65,536 upload bytes in total. The [API](api.md#limit-a-research-grant)
also supports narrower budgets. Results-only with a known dataset ID can
use `history` with `kind` set to `runs`. A new review is needed for any
additional authority.

### Supply a secret without saving it

Use an isolated process environment populated by a trusted runtime secret
facility. Pass `LITECOMPUTE_TOKEN` and `LITECOMPUTE_URL` only to the
intended client. Never put a token in a command, a prompt, project settings,
a notebook, a URL or client logs. The token is separate from owner pairing
and all provider keys. The adapter has no credential file or refresh token.
An operator with control of the host or another process allowed to inspect
the environment can read it. Avoid broadly inherited environments, shell
tracing, crash reports and untrusted plugins. Keep agent shell access
separate from secrets.

For a one-off local CLI request this example prompts privately, runs the
client and drops the child environment on exit. Run from the checkout.

```sh
python3 - <<'PY'
import getpass, subprocess
env = dict(LITECOMPUTE_URL="http://127.0.0.1:8761",
           LITECOMPUTE_TOKEN=getpass.getpass("Temporary client token: "),
           PATH="/usr/bin:/bin")
subprocess.run(["./litecompute", "client", "discover"], env=env,
               input=b"{}", check=True)
PY
```

Expect `ok` to be true, `schema` to be `litecompute.client/v1` and
`data.api` to be `v1`. Check `client.datasets`, `client.grants`,
`client.budget`, `client.usage`, `expires` inside `client` and library limits.
Discovery never contacts a dataset provider.

## MCP setup

Use an absolute path to a verified executable on the client machine.
Replace `/opt/litecompute/litecompute` throughout. Use a private configuration
you control. Set the two environment variables at process launch. Each
example starts in read-only mode. Add `--write` after the profile only for
a reviewed grant with a budget. A client flag alone cannot grant access.

### Codex

In an isolated Codex configuration use this [stdio server entry](https://developers.openai.com/codex/mcp/).
The [environment allowlist](https://developers.openai.com/codex/config-reference/)
forwards names without writing the values.

```toml
[mcp_servers.litecompute]
command = "/opt/litecompute/litecompute"
args = ["mcp", "--profile", "local"]
env_vars = ["LITECOMPUTE_URL", "LITECOMPUTE_TOKEN"]
```

For a remote LiteCompute service, pass `LITECOMPUTE_URL=https://study.example.test`
through the launcher with a scoped token and use
`args = ["mcp", "--profile", "hosted"]`. Replace the example origin.
Check `codex mcp get litecompute`. Remove with `codex mcp remove litecompute`
or remove the entry from the isolated configuration.

### Claude Code

Use a private local registration as described in the
[Claude Code MCP guide](https://code.claude.com/docs/en/mcp). Choose one
command. Start Claude Code with the intended runtime environment.

```sh
claude mcp add --transport stdio --scope local litecompute -- /opt/litecompute/litecompute mcp --profile local
```

For a reachable HTTPS service set the same hosted origin as above and use

```sh
claude mcp add --transport stdio --scope local litecompute -- /opt/litecompute/litecompute mcp --profile hosted
```

Check `claude mcp list`. Remove with `claude mcp remove --scope local litecompute`.
A connected transport still needs a valid grant to call `discover`.

### Generic stdio client

Launch `/opt/litecompute/litecompute mcp --profile local` or
`/opt/litecompute/litecompute mcp --profile hosted` with private pipes.
Send one UTF-8 JSON object per line. Read the first response and verify
the returned protocol version before sending the notification and calls.

```jsonl
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"study-reader","version":"1.0.0"}}}
{"jsonrpc":"2.0","method":"notifications/initialized","params":{}}
{"jsonrpc":"2.0","id":2,"method":"tools/list","params":{}}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"discover","arguments":{}}}
```

The first assistant request can be *Check my grant and find the pinned
exact straight-line method. Explain what data it needs. Make no changes.*
Look for `ols1@1.0.0`. Check availability again with a specific version
before drawing conclusions. A role-compatible schema cannot establish
independent sampling, nonconstant predictors or a defensible design.
Read the [design rules](methods/design.md) and [scientific holds](methods/discrepancies.md).

The adapter negotiates [2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
or `2025-06-18`. For other initialization offers it returns `2025-11-25`.
Disconnect on an unsupported response. This is a bounded
[stdio](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)
[tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
implementation in the pinned Go standard library. We reviewed the
[Go SDK](https://github.com/modelcontextprotocol/go-sdk) and kept this
small interface dependency-free. It does not implement the newer
[per-request transport metadata](https://modelcontextprotocol.io/specification/latest/basic/transports).
The [current tools specification](https://modelcontextprotocol.io/specification/latest/server/tools)
also describes capabilities beyond this profile.

**Direct remote MCP is disabled.** There is no `/mcp` endpoint. An
independently verified [authorization service](https://modelcontextprotocol.io/specification/latest/basic/authorization)
is still required for HTTPS Streamable HTTP, including protected resource
metadata, OAuth 2.1, PKCE, resource indicators, origin and token audience
checks, narrow scopes, expiry and revocation. Never forward an application
bearer to a data provider. The hosted profile above runs stdio locally.

## CLI and tool reference

`./litecompute --help` lists commands. `./litecompute client --help` lists
tools. `./litecompute client schema preview` prints the machine contract.
The CLI reads one JSON object on standard input and writes one JSON object.
After private environment injection, try

```sh
printf '%s\n' '{"query":"ols1","limit":1}' | ./litecompute client --profile local methods
printf '%s\n' '{}' | ./litecompute client --profile hosted discover
```

| Tools | How to use them |
| --- | --- |
| `discover`, `datasets`, `versions`, `inspect` | Check limits, select authorized IDs, then examine schema, units, missingness and lineage. No sample rows. |
| `methods`, `preview` | Pass `version` and a full pinned `recipe` to preview. Inspect counts, exclusions, estimates of resource use and the proposed effect. |
| `history`, `job`, `result` | Supply `dataset` and `kind` of `jobs` or `runs`. Recover a job ID, poll its state and request its run after success. |
| `diagnostics` | With row access, request fitted diagnostics by `run`. The adapter omits raw predictors and responses. `sourcePageSha256` refers to the complete REST page. |
| `upload`, `validate`, `freeze` | Preview and confirm base64 bytes with a known dataset. Validate a typed schema. A replacement invalidates the old review. Confirm the returned draft approval to freeze. |
| `prepare` | Preview typed transformation steps, inspect the new schema and confirm a derived version. |
| `submit`, `cancel` | Submit the identical reviewed recipe or request a stop by job ID. A job may already have completed. Read its final status. |
| `export`, `replay` | Confirm a receipt export for the exact audience or rerun against originals with no cache. Fetch the relative artifact path from the configured service only. |

The last four rows require `--write`. Use the exact `approval` from a
preview and a fresh 16–100 character `operation` key for the matching
change. Keep the same key when retrying the identical change. An approval
binds inputs. It does not represent human consent. Check the effect and
the scope of any standing authorization. Never submit a second job to
resume polling. Stopped work requires a new reviewed submission.

Pages default to five and accept `limit` from 1 to 10. Follow `nextOffset`
until absent or empty. Requests are bounded to 128 KiB, REST reads to
2 MiB and structured data to 48 KiB. For larger results use authorized
[REST pagination and exports](api.md). Treat any `review…` flag as a
reason to check the original record before interpreting a result.

| CLI exit | Meaning and next action |
| --- | --- |
| 0 | Check `data`. An accepted job may still be queued. |
| 2 | Check JSON, command, grant format and exact origin. |
| 3 | Check expiry, scope and current source rights. |
| 4 | Check eligibility, consent, schema and stale previews. |
| 5 | Inspect allowance, queue and storage. Stop on `CLIENT_BUDGET`. |
| 6 | Verify service version, HTTPS trust, size and reachability. Redirects are refused. |

The CLI and MCP `structuredContent` share `schema`, `ok` and either
`data` or `error.code` and `error.status`. MCP transport errors use
JSON-RPC codes. Revoke access, remove the registration, close the pipes
and discard the temporary environment to disconnect. No daemon is left.

## Reproduce without a model

Use **Also import and prepare versions** and explicitly authorize recurring
use for the synthetic Motion dataset. Each command creates one new version
and spends two job attempts. Use a fresh grant per example. All three
require the `lab` receipt audience.

```sh
python3 -B examples/motion_client.py
python3 -B examples/tools_client.py ./litecompute cli
python3 -B examples/tools_client.py ./litecompute mcp
```

[Python REST](../examples/motion_client.py) and the
[CLI and MCP harness](../examples/tools_client.py) compare the exact slope
with an independent fraction calculation. They verify both hash sets and
the replay state. The expected core SHA-256 is
`f337ff1d9f71253284c54fa89c1883f594d7cf87eccc105a749fae69845ff424`.

For Jupyter, start a trusted kernel with the private environment and the
two example modules on the import path. Avoid saving any client object,
token or unfiltered table in cell output.

```python
from examples.motion_client import API, run
session = API().get("/session")
print(session["api"], session["profile"])
# Only on the authorized synthetic dataset, with two job attempts remaining.
print(run())
```

For a read-only HTTP call the following raw request shows the wire format.
Supply the credential through a private request builder. Omit Origin on
a non-browser bearer request. Never log the Authorization field.

```http
GET /api/v1/methods?q=ols1&limit=1 HTTP/1.1
Host: 127.0.0.1:8761
Authorization: Bearer <temporary-client-token>
Accept: application/json
```

See the [client checks and measured overhead](evidence/clients.md) for
tested versions and limits of the evidence.
