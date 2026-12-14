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
or redistribute a file. The provider sees the outbound IP, a product
User-Agent, approved search words, record identifier and any approved file
key. Never search for personal or confidential information.

The [User-Agent guidance](https://developers.zenodo.org/#rate-limiting)
allows a contact with the product name. Only the owner can supply a public
contact for one specific search page. Leave both controls blank for
anonymous access. An approved address goes into that page's User-Agent
header. It appears in neither URLs nor returned metadata. No next page,
lookup, transfer, test or delegated client inherits it. The same conservative
limits apply. A runtime operator or the provider may see the header.
Never enter a private address or a token here.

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
A conflicting media type, duplicate header for the media type or partial
response blocks import. An open record can contain inaccessible files.
The projection excludes hidden or restricted attachments, rejects duplicate
file keys and honors stricter record and metadata flags. Any loss of access
at the required metadata refresh stops the transfer.

A search page must contain an explicit list, even for zero matches.
Every entry needs a distinct positive record number, including hidden
entries. Contradictory or missing identities invalidate the page. A valid
empty list and a page containing only restricted files both show no
eligible files. A next link is only a signal to offer another review. The
service constructs the next numbered page itself and stops at page 100.

The browser checks the preview's limits, debit units and deadline before
showing a confirmation. It checks the returned record, file keys and
[metadata digest](../api.md#check-a-public-record) before offering files.
If the session or preferences change while a search completes, review
current usage before starting again. A sent request can count even when
its reply is unusable. A failed local status check leaves **Disconnect**
and **Refresh local usage** available. Neither sends a public request.

The coordinator reserves the entire file, 64 KiB for its draft, reader
capacity and scratch before the refresh. One file reservation stays live
through the sandboxed inspection and catalogue write. The reservation
must belong to this library. A missing or released reservation, the wrong
reader, or even one byte too little stops the refresh before dispatch.
A preview does not reserve a download. Another client may use the last file
attempt or spend the remaining bytes while the owner is reading the preview.
The refresh transaction rechecks both file limits before it charges metadata.
If capacity has gone away, the request stops without a new provider call.
The file request checks the limits again and reserves its own allowance.
It hashes the quarantined stream with SHA-256 and checks the advertised
checksum. A provider MD5 serves only as a transfer compatibility check.
After a prefix check, a sandboxed reader inspects the header and a sample
of up to 12 observations before a draft can enter the library. A failed
inspection discards the file and retains its usage. Disconnecting or
replacing the session also stops an inspection in progress. Review the
schema and validate every row before freezing a version. No provider URL
goes to a worker. Remote metadata and file caching are off.

### Destination checks

The [outbound client](../../internal/provider/client.go) rejects a whole
DNS answer if any address is ineligible. It connects to the first approved
literal address, requires the peer to match it on port 443 and checks TLS
against the fixed service name. The address check rejects scoped literals
before mapping IPv4. It limits native IPv6 to the
[allocated unicast space](https://www.iana.org/assignments/ipv6-address-space/ipv6-address-space.xhtml)
with additional special-use exclusions. Check
[IPv4](https://www.iana.org/assignments/iana-ipv4-special-registry/iana-ipv4-special-registry.xhtml)
and [IPv6](https://www.iana.org/assignments/iana-ipv6-special-registry/iana-ipv6-special-registry.xhtml)
registries at review time. The exclusion list also covers the
[Azure host platform address](https://learn.microsoft.com/en-us/azure/virtual-network/what-is-ip-address-168-63-129-16).
Keep the route off if the host's routing, name resolution or egress policy
could redirect a permitted address to a private service.

Verify both checks without DNS or public traffic. The API test uses an
owner and a client sharing the synthetic guest connection. It spends the
last transfer or all but one byte of the second file before confirming
the second selection. Check that the refusal, its retry and the stale
confirmation all leave the ledger unchanged.

```sh
go test -race -count=1 ./internal/provider
python3 tests/contract/provider_late.py "$exe"
```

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
partial file consumes its received bytes. Pacing and attempt windows
start at dispatch, including when a database wait delays the request.
Byte capacity returns a full day after the response ends. If a file arrives
17 seconds after dispatch, the attempt becomes available 17 seconds before
its bytes. Review both UTC release times before confirming a transfer.
An interrupted response with no payload uses one attempt and zero bytes.

The [rolling window tests](../../internal/provider/payload_test.go) use
a controlled clock and a local response. A previous build used the start
for both windows. The current build writes a separate start for each
positive file debit and keeps the final time in the original ledger.
The write is atomic. This also leaves an older reader with a conservative
charge on rollback. For older entries without a separate start, the
payload window includes an extra ten minutes to cover the longest service
deadline. Some imported recovery controls also lack a separate start.
A malformed start blocks new sends. An unresolved reservation after
interruption keeps its full debit for a new rolling day from recovery.
If a recorded time is later, the service requires the clock to catch up.

The [storage checks](../../internal/provider/damaged_test.go) validate
the complete ledger before authorizing a request or writing recovery
controls. Invalid timestamps, negative bytes, payloads charged to metadata,
an empty reservation or a damaged or orphaned dispatch time stop provider
use. The owner sees `LEDGER`. Preserve the original catalogue and the
latest controls. Do not delete rows, guess when a request ended or retry
with a new key. Restore a verified snapshot and controls in isolation.
The local catalogue and offline studies remain usable when the problem is
confined to provider accounting.

The same check examines every stored cooldown, including expired ones.
Only the installation-wide pause and Zenodo pause are recognized. Missing
deadlines, negative or oversized retry counts and unknown reset scopes
block dispatch. Recovery validates each incoming pause before merging
deadlines. A later pause cannot conceal a damaged entry. Historical times
beyond the supported calendar stay blocked through the last supported day.

[Restore](../../internal/catalog/provider_test.go) rejects conflicting
amounts, times or other fields for the same settled reservation. An
interrupted file retains the full reservation from the later of the
recorded time and recovery. The pause starts at millisecond precision.
[A separate exercise](../../internal/provider/provider_restore_test.go)
combines an earlier 64 MiB charge with a later 13-byte interruption.
The latest controls lack the later dispatch time. They preserve settlement
and add ten minutes to the rolling byte window. The service refuses the
first byte at one millisecond before release and admits the exact
remaining amount at release. The test uses synthetic counters and no
external connection.

Repeated headers and overlapping responses use the smallest allowance
through the latest reset. If a response increases the limit or reports
only a later reset during an active window, we cannot tell which shared
bucket changed. LiteCompute keeps the stricter restriction until that
reset. A balance with unavailable timing holds for at least one hour
and one second.

There are no automatic retries. A 429 or reported zero balance pauses
the installation through the later of the Retry-After delay and the
known limit reset. A Retry-After header on another status, including
503, can also pause work. Missing or invalid timing on a 429 starts at
60 seconds plus jitter. Further incidents increase that backoff
up to 1,024 minutes plus jitter. Values beyond year 9999 keep the
connection blocked through that year. Disconnect and investigate such
an unusual response. A pause can outlive the job and a restart. An
installation cannot observe other users behind the same outbound IP.

Review remaining capacity, earliest local releases and blocking reasons
before sending. File eligibility also depends on capacity for the fresh
record check. A recorded time is a chance to check again. Other windows
or a new provider response may still block a request. Reducing a limit below
existing usage blocks future dispatch until consumption expires. Replacing
a credential, resetting preferences or restarting cannot clear the ledger.
After **Save limits**, wait for the local confirmation and check the
effective values. Limits can be lower than requested. A second tab can
supersede a saved change. Use **Refresh local usage** to load the current
preferences after a conflict. **Review defaults** shows what would change.
An edit discards that preview. Confirming **Reset and disconnect** keeps
saved data and usage, restores owner preferences and ends the session.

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
field. Replace owner preferences with all nine fields and a matching
revision. Values must be whole numbers between zero and 9,007,199,254,740,991
so that a browser and the catalogue retain the same integer. Pacing is at
most 86,400,000 milliseconds. A large request never raises the operator or
provider ceiling. Invalid replacements leave all preferences intact.

### A transfer interrupted at the deadline

A recorded reservation can exist before a transport starts. Check the
[deadline test](../../internal/provider/windows_test.go) offline with
the pinned Go toolchain and a populated module cache.

```sh
GOPROXY=off go test -race -count=50 -cpu=1,3 -run '^TestPartialAndDeadline$' ./internal/provider
```

In a [PR job at cc56008](https://github.com/sezeryavuz/lite-compute/actions/runs/49275980190/job/151606168056)
the original test expected three bytes and read a zero ledger. It set a
100 ms deadline before storage admission. The log did not record whether
the transport started. A local reproduction at that revision waited
125 ms after observing a pending debit and before returning from the
provider clock check. All three trials reached the deadline with a zero
ledger and failed that assertion.

The test at `1ee40f9` advances [Go test time](https://pkg.go.dev/testing/synctest)
at two separate points. It still uses the real catalogue and a simulated
transport. The deadline stays at 100 ms.

| When the deadline fires | Sends | File attempts charged | Payload bytes charged |
| --- | ---: | ---: | ---: |
| The reservation is visible, before dispatch | 0 | 0 | 0 |
| The response returned three bytes and the next read blocked | 1 | 1 | 3 |

Neither case leaves a file, a pending debit or staged bytes. The partial
response must close. An already cancelled follow-up cannot change usage.
Both cases passed 100 times each on Apple silicon with the race detector.
Four isolated test builds each failed the intended case after one change
to dispatch, reservation release, partial byte accounting or response
closure. The production ledger and provider limits stayed unchanged.

## Client access

A recently signed-in owner can issue short-lived, explicit grants through
`POST /api/v1/clients` after enabling the anonymous connection. A scoped
token has no settings, credential, connection or reachability-test authority.
It cannot use a synthetic token. Disconnect, reset, reconnect or credential
replacement invalidates provider access even if the separate dataset grants
have time left. Revoke the whole client in **Settings → Clients** to stop all
its access. The owner can inspect common usage. A client receives only
remaining capacity, known release times and fee information.

* With `provider:discover`, preview a public search or lookup through
  `POST /api/v1/providers/zenodo/previews`. Confirm one exact page through
  `/api/v1/providers/zenodo/searches`. The next page needs its predecessor's
  search ID, identical terms and page size. A confirmed record GET needs
  `X-Confirmation` and a fresh operation key. Pass `X-Search-ID` for a
  selected search result. The service remembers the originating search
  even if that header is omitted.
* A client also needs `provider:fetch`, `data:read` and `data:write` to
  preview and confirm a transfer. Choose an explicitly permitted dataset
  with matching file rights. The session binds the record, version, file
  declaration and metadata digest to the client that reviewed them.
  `POST /api/v1/datasets/{id}/fetches` consumes the separate confirmation.
  The preflight and any resulting file debit use the installation ledger.
  Nothing is fetched when issuing the token.
* Row access alone omits the stored provider `origin` from draft and
  version responses. The owner can read it. A client reading the data
  also needs `catalog:read` and permission to share metadata to see it.
  A client that performs an authorized lookup still sees its own
  search results. Use the `ETag` returned to the client that reviewed
  the schema when freezing. A validator from a view that includes
  undisclosed metadata will fail with `412`. Validation, retries and
  freezing keep the complete acquisition record in the private library.
* Same-origin browser GETs can omit
  [Origin](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Origin).
  Only the confirmed record GET accepts an absent Origin with both
  [Sec-Fetch-Site](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Sec-Fetch-Site)
  set to `same-origin` and
  [Sec-Fetch-Mode](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Sec-Fetch-Mode)
  set to `cors`. It still requires the session cookie, allowed host,
  CSRF token, confirmation and operation key. Any supplied Origin must
  match the installation.

Exercise delegated access with `tests/contract/provider_access.py`. The
test uses the isolated transport and compares two separate clients.
`tests/contract/record_browser.py` covers record lookup, file consent,
transfer review, upload validation, a single-page synthetic contact and
preference reset in a narrow browser. `tests/contract/provider_edits.py`
delays each local response and checks conflicting edits from another client.

## Review and share a file receipt

After a transfer, expand **File receipt** on the draft. If the browser
lost the response, open the saved draft from the library before trying
a new download. Check the selected format, record number, version DOI,
file, provider checksum, local SHA-256 and metadata digest. Schema
validation, freezing, analysis and repeat runs preserve this evidence.
Reviewing the saved information uses no request allowance. After freezing,
[find the version by record number](../api.md#find-a-saved-acquisition)
even with the provider disconnected.

A new export leaves the record out. In **Export**, select **Recipe** or
**Full**, check the option to include provider records and use **Review
files**. Changing the mode clears the choice. Check each source in order,
especially for a join. A file name can itself reveal study information.
Keep the option off when a source, audience or file name is sensitive.
The summary-only export never offers it.

[File receipts in the API](../api.md#include-a-provider-file-receipt)
describes the permission and integrity checks. A matching recipe can
be replayed with independently obtained local files. A recipient sees
the original sender's declarations during inspection. The new library
records a local import. Retain the original bundle and separately
verified manifest digest if the acquisition history matters.

The synthetic exercises in `provider_transfer_browser.py` cover changed
reviews, a lost response and recovery. `provider_sharing.py` checks
joined inputs, separate withdrawals and altered metadata.
`provider_export_browser.py` follows consent and replay in two libraries.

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

### Check the simulated credential boundary

Use 16 to 512 visible ASCII characters without spaces. The server
requires exactly one `Submission-Id` in addition to the operation key
for entry or replacement. Generate it separately from the token.
A test preview does not decrypt the stored value or spend an attempt.

The [session implementation](../../internal/provider/session_secret.go)
uses [Go's AES-GCM with a random nonce](https://pkg.go.dev/crypto/cipher#NewGCMWithRandomNonce)
in memory. A new 256-bit key protects just one synthetic value.
The authenticated metadata binds the library process, owner session,
random handle, connection generation, expiry, provider, profile, account,
tier, operation, verb and destination. A replacement is authenticated
before switching. Removal clears the retained byte buffers. After
admission the simulated transport can receive the header for one confirmed
test. Authentication failure cancels the grant and returns the unsent
reservation. No other operation receives a credential.

The [substitution tests](../../internal/provider/session_secret_test.go)
check 256 rotations, isolation of two libraries, altered fields, wrong
destinations, damaged records and cancellation before transport. The
[restore test](../../internal/provider/provider_restore_test.go) retains
copies in test memory to model a stale external binding. It checks both
the data backup and independent restore controls. No test uses a system
credential store.

The service retains both the temporary key and the encrypted record in
the same process. This protects the association between the record
and the session. It cannot guarantee memory erasure or provide an
independent key boundary. Following the [OWASP key separation guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html#separation-of-keys-and-data),
keep persistence disabled pending independent storage and security review.
OS isolation, sync exclusions, backup exclusions and key retirement
would require evidence on each supported installation.

There is no persistent credential path. Runtime administrators can inspect
process memory or replace the service. Session-only storage cannot protect
against such an operator, browser extensions, a compromised device or
malicious proxies. Keep body capture, crash dumps and sensitive tracing
disabled. Store independent withdrawal and accounting controls separately
from a backup. Restore leaves every connection off and applies a conservative
outbound pause for at least 24 hours. A longer provider window might
have started after the backup. New controls preserve its reset as a
pause for the entire origin, even if some allowance remained. They
contain no raw header values. Missing or malformed fields in a stored
window stop both dispatch and control export. Recreate controls with
the updated binary from the intact library before rollback. Older
control files cannot establish that a later window was captured.
Review [the recovery procedure](../maintenance/release.md) before
reconnecting.

The simulation's first record has a string identifier with leading zeros.
Record 2 has a valid advertised checksum and duplicate CSV headers.
The rejection test verifies one debit across a retry and no draft or file
after restart. These commands exercise only isolated fixtures. The Python
tests start their own temporary library in simulation mode.

```sh
go test -race ./internal/provider
for suite in providers provider_settings provider_access provider_quarantine provider_browser record_browser
do
  python3 "tests/contract/$suite.py" "$exe"
done
```
