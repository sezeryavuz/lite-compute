# Public data and private provider settings

LiteCompute starts in local-only mode. Import files and run or replay studies
without a provider, account or key. Opening **Settings → Providers** reads
only this library's policy and ledger. No analytics, polling of external
services or automatic connection is needed.

## Reviewed public route

The [versioned registry](../../internal/provider/profile.go) describes the
single public read profile, reviewed 13 December 2026, due for recheck before
13 March 2027 UTC and on each release. The review used Zenodo's
[principles](https://about.zenodo.org/principles/), [public access policy](https://about.zenodo.org/policies/)
and [API documentation](https://developers.zenodo.org/#rate-limiting).
The documented public guest path has no account or payment mechanism.
Payable provider fees are capped at USD 0. No metered, authenticated,
deposit, restricted or private operation can be enabled through preferences.
An invalid or expired review disables dispatch.

[Zenodo's terms](https://about.zenodo.org/terms/) restrict access to
non-military purposes. Public metadata has reuse conditions and may contain
contact data. Review the [record version](https://help.zenodo.org/docs/deposit/about-records/)
and [file license](https://help.zenodo.org/docs/deposit/describe-records/licenses/)
separately. Visibility alone cannot establish permission to process, retain
or redistribute a file. The browser does not send contact information.
The provider sees the outbound IP, a product User-Agent, approved search
words, record identifier and any approved file key. Never search for
personal or confidential information.

The anonymous wire mapping is provisional. Only controlled synthetic
responses have been tested. A later, separately authorized compatibility
check is required. The operator flag `--zenodo` makes this profile available
for deliberate session connection. No public traffic occurs solely from
starting the service. Do not enable on a host without reviewed outbound
access, DNS and TLS policy and end-to-end request redaction.

| Operation | Data and accounting | Additional guard |
| --- | --- | --- |
| Search | Public search words in the approved query, 10 results at most | Quoted terms only, fixed origin, pages require separate review |
| Test | One fixed public record request | No file, reports reachability only |
| Record | One numeric record ID | Open published version, DOI, eligible files and rights |
| File | One metadata refresh plus one file attempt and actual bytes | Confirmed size, digest, license, DOI, record, key, access, dataset and capacity |

All destinations are GET requests under `https://zenodo.org/api/records`.
The service builds each path locally, checks resolution and the connected
address and rejects redirects and supplied URLs. It limits metadata to
1 MiB and applies a 30 s inactivity timeout plus the profile deadline.
File downloads require identity encoding and the exact advertised length.
They are staged privately. A provider MD5 verifies transfer compatibility
only. LiteCompute also hashes the entire original with SHA-256. Review the
schema and freeze the resulting draft before analysis. No provider URL is
passed to a worker. No remote metadata or file cache is enabled.

## Free-use controls

The [published guest rates](https://developers.zenodo.org/#rate-limiting)
are 60 requests per minute and 2,000 per hour, plus 30 searches per minute.
LiteCompute bounds the whole origin at 48/min and 1,600/hour with a minimum
1.25 s start interval. Search has a further 24/min and 2.5 s spacing.
Every provider would also draw from the same installation ledger. The
local defaults allow one in flight, one second or longer between starts,
four metadata attempts per search, and 40 metadata attempts per rolling
24 hours. Upstream daily allowances are unknown. The separate file pool
allows two confirmed attempts and 128 MiB of payload per rolling day.

Each page, refresh, lookup, test, preflight and deliberate retry consumes
a metadata attempt. File attempts are charged separately. Preview,
disconnected work and a repeat returning a prior status are free. A
partial file consumes its received bytes. An unresolved reservation after
interruption keeps its full debit for a new rolling day from recovery. If
the recorded time is later, the service requires the clock to catch up.
Pacing starts at dispatch, including when a database wait delays a request.
Repeated response headers use the smallest allowance and latest reset. A
provider pause can outlive the job.
There are no automatic retries. A 429 applies the later of a valid
Retry-After or reset signal, with at least 60 s of conservative backoff
and jitter when Retry-After is missing or invalid. A lower observed
remaining balance can reduce headroom across restarts. An installation
cannot observe other users behind the same outbound IP.

Review remaining capacity, earliest local releases and blocking reasons
before sending. File eligibility also depends on capacity for the fresh
record check. A recorded time is a chance to check again. Other windows
or a new provider response may still block a request. Reducing a limit below
existing usage blocks future dispatch until consumption expires. Replacing
a credential, resetting preferences or restarting cannot clear the ledger.
The **Reset** preview lists what changes. Confirmation disconnects the
session and leaves saved data, accounting and quotas intact.

An operator can lower the ceiling using `--provider-limits FILE` and a small,
regular JSON file. Missing fields use product defaults. Example for a
shared IP with a lower allocation

```json
{"paceMs":3000,"metadataAttempts24h":30,"transfers24h":1,"bytes24h":33554432,"cacheMiB":0}
```

Allowed fields are `paceMs`, `concurrent`, `pageSize`, `searchAttempts`,
`metadataAttempts24h`, `transfers24h`, `bytes24h`, `cacheMiB` and `cacheHours`.
A longer interval or smaller allowance wins. Unknown fields, negative
values, nulls or duplicate keys are refused. The file has no credential
field. Owner preferences use the same names.

## Credentials and recovery

Only `--simulate-providers` displays a synthetic bearer-token field.
This mode has no network transport. Use only generated test values.
The field is write-only and the server binds the handle to the session
and connection generation. The synthetic token is scoped to one test
operation. Disconnect to use anonymous operations. Changing or removing
a credential requires a recent owner login. Replacing it cancels pending
use of the previous generation. Disconnect, logout, expiry, process exit
and restore invalidate the session. Disconnecting cannot revoke access
at another service or undo earlier disclosures. Revoke any actual outside
grant at its issuer.

There is no persistent credential path. Runtime administrators can inspect
process memory or replace the service. Session-only storage cannot protect
against such an operator, browser extensions, a compromised device or
malicious proxies. Keep body capture, crash dumps and sensitive tracing
disabled. Store independent withdrawal and accounting controls separately
from a backup. Restore leaves every connection off and applies a conservative
outbound pause. Review [the recovery procedure](../maintenance/release.md)
before reconnecting.

Exercise only the isolated fixture with `python3 tests/contract/providers.py
"$exe"`, `python3 tests/contract/provider_browser.py "$exe"` and
`go test -race ./internal/provider`. The first two tests create their own
library and pass the simulation flag themselves.
