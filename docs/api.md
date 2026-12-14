# REST and offline replay

The service has one development interface at `/api/v1`. Start with
[scoped clients, CLI, Python and MCP](connect.md) or use HTTP directly. Read the
[OpenAPI 3.1.1 document](../web/openapi.json) offline. With a `methods:read`
grant, `GET /api/v1/openapi.json` returns the same document from the running
binary. All references are local. Check the API major, pinned method, current
availability and rights before reading a result. Refuse unknown protocols or
methods. The [workflow test](../tests/contract/interface.py) exercises every
operation against an isolated service. Its provider traffic is synthetic.

## Find an eligible method

An owner's `GET /api/v1/session` includes the active `components` and
selectable `methods` under the [operator selection](operations/local.md#select-components-and-methods).
Scoped clients can use the method catalogue with `methods:read`. An
unavailable reader returns `READER`. An unavailable method or an attempt
to cross exact and general table representations returns `METHOD`. A
replay requiring an unavailable component returns `BLOCKED`.

`GET /api/v1/methods?q=half%20credit` finds the Mann–Whitney
procedure by its tie convention. Search also covers the question,
assumptions, eligibility, dimensions, version and title. Supply the local
`version` parameter to check the table representation and assign distinct
columns to the requested roles. This needs a data grant on the version.
Access checks apply to its ancestors too.

Every item gives a stable method ID, recipe schema, current availability,
blocked reason, question, eligible designs, sampling unit, input fields,
units, precision, cost, limits, possible warning codes and paths to
reference tests. The latter are relative to the source checkout at the
reported build revision. Withheld entries stay visible for diagnosis.
The client should preserve the selected ID and surface its blocked reason.
Check the `retired` array for older versions. Never silently select a
replacement when opening a historical receipt.

* `missingDefault` is the default request value. `missingChoice`
  describes the permitted alternative or fixed behavior. For a profile,
  `include_missing` means that all selected observations contribute.
  Keep `missing` set to `stop` for that method.
* `S` covers scans or spillable operations, `V` bounded vector work,
  `K` finite categories and families, and `X` a full design matrix.
  Apply the relevant profile limits together with each method's limits.
* Schema compatibility cannot establish independence, completeness,
  full rank or the success of a numerical solve. Review
  [sampling design](methods/design.md), preview the exact selection and
  check the saved diagnostics before interpreting any estimate.

## Authorize the smallest useful client

Use the exact loopback address printed by the local service. Do not follow
redirects, resolve links in research data or pass authorization through
query strings. The browser pairs with the owner code. Browser changes need
the session cookie, exact origin and `X-CSRF-Token`. A new start invalidates
the old session and all client tokens.

**Settings → Clients** defaults to a temporary result reader. The owner can
also authorize scoped computation and imports when source rights permit. The owner API
also accepts explicit grant lists at `POST /clients` within five minutes
of owner sign-in. Scope each client to the intended datasets and duration.
Keep the one-time token in memory. Send `Authorization: Bearer …`
in a header. End the grant in the same panel. Timeouts are at most one hour.
A client can see only objects within its scope. Current restrictions on
every contributing source apply each time it reads, computes or exports.

Check the dataset title and short ID on the token page before using it.
Changing duration requires a new confirmation. If you change the review,
start another search or leave that page before the reply arrives, the
browser discards the token and requests revocation. If the connection
breaks or you close the tab, check the active grants before issuing
another one. Revoke any unused grant. Stopping the service also
invalidates all temporary grants.

| Example | Grants | Information exposed |
| --- | --- | --- |
| Read a permitted result | `run:read` | A filtered receipt |
| Check two permitted receipts | Also `methods:read` and `export:result` | Method details, approved summaries for the named audience |
| Run on existing input | `data:read`, `methods:read`, `run:create`, `run:read` | Rows, designs, authorized diagnostics and resulting calculations |
| Import and freeze | `dataset:create`, `data:write`, `data:read` | Includes access to data added by the client |
| Search public records | `provider:discover` | Reviewed terms and record IDs, anonymous connection only |
| Retrieve one permitted file | `provider:discover`, `provider:fetch`, `data:read`, `data:write` | Includes reading and writing the named destination datasets |
| Full transfer | `run:read`, `data:read`, `export:result`, `export:data` | Every original byte including unused measurements, plus available diagnostics |

Add `catalog:read` for dataset searches and stored provider provenance
in a draft or version. The dataset must also allow metadata sharing.
Cancellation requires `run:cancel` with `run:read`. Provider settings, keys, connection tests, grant administration
and deletion stay with the owner. [Provider access](operations/providers.md#client-access)
needs a separate, already enabled anonymous connection. A new connection
requires new provider grants. The [disposable example](../examples/receipt_client.py) accepts a
single request on standard input. [consumer.py](../tests/contract/consumer.py)
issues a restricted token, starts the example in a private directory and
checks matching, denied, unavailable and incompatible responses without
exposing the token to the terminal or command line. Run it with

```sh
python3 -B tests/contract/consumer.py ./litecompute
```

### Limit a research grant

The bearer response to `GET /session` includes `api: "v1"`, `profile`,
`limits` and `client` with its opaque ID, absolute expiry, dataset IDs and
grants. `methods:read` adds `readers`. Each method links its exact input
`schema` and shared `resultSchema` to the local OpenAPI document. The
`Result` object describes the full result. A result-only client gets the
smaller `Receipt`. Use a known method and [review the design](methods/design.md)
before interpreting an estimate. A compatible table still needs a validated
recipe, an eligible population and a successful calculation.

For owner-only `POST /clients`, include `budget` to bound a temporary
client. Use the session cookie, CSRF header, exact Origin and a fresh
Idempotency-Key. The following Python expression builds the body for one
authorized dataset. Set `dataset_id` to the confirmed 26-character ID.

```python
import time
body = dict(
    datasets=[dataset_id], expires=int(time.time()) + 600,
    grants=["catalog:read", "methods:read", "data:read", "run:read",
            "run:create", "run:cancel", "export:result"],
    budget=dict(requests=100, jobs=2, uploadBytes=0, recurring=True),
)
```

The owner sees `budget` and `usage` in `GET /clients`. The client sees its
own counters in `GET /session`. These counters, including the last use in
Unix seconds, live in memory until revocation, expiry or shutdown. Revoke
with `DELETE /clients/{id}` before issuing a replacement. Never save the
returned bearer in a notebook. No provider authorization is included.

* Requests range from 1 to 1,000. Scoped calls charge a request even on
  retries. Session inspection, sign-out and cancellation remain available
  when the budget is spent. Authorization still applies.
* Jobs range from 0 to 20. More than one needs `recurring: true`.
  Submissions and replays use the same pool. Byte limits range from
  0 to 134,217,728. Uploads require `Content-Length` and `data:write`.
  New attempts debit before work and retain the charge on failure. A
  matching idempotent retry does not spend a second job or upload.
* All four budget fields are required together. Existing unbudgeted
  grants retain their original REST behavior within library limits.
  The CLI and MCP require a budget for write tools. A budgeted research
  grant cannot include provider scopes. The more restrictive service
  limits and current source rights always apply. `429 CLIENT_BUDGET`
  means the owner must review further access.
* Choose a narrow scope. For an empty library the owner can create a
  dataset with `POST /datasets` using `NewDataset` and a confirmed
  `Rights` declaration. Issue access only to the resulting dataset ID.
  The adapter accepts bytes directly. It cannot open local paths or
  fetch remote files. The [disposable client test](../tests/maintenance/client_workflow.py)
  demonstrates the entire sequence with synthetic data.

### Compare two exact-line receipts

The [standalone reader](../examples/receipt_client.py) uses only the
Python standard library. Issue a short-lived token for `methods:read`,
`run:read` and `export:result` on the selected dataset. The approved
result audience must be `lab`. Pair the caller to a known local process
and port. A different local program on that port could see a token sent
to it. Use a private pipe from the caller. Keep the value out of command
arguments, environment variables, files, URLs and terminal history.

Run `python3 -IB examples/receipt_client.py` with one UTF-8 JSON object
on standard input. Its only fields are `api` (the string `v1`), `port`
(an integer), `token`, `original` and `replay`. Use distinct run IDs.
The input is limited to 4 KiB. Each response is limited to 64 KiB.
The reader contacts only IPv4 loopback and never follows redirects.

It checks two export previews, their confirmation tags, audience, run
and export identifiers, the single allowed part, its length and SHA-256.
For each `ols1@1.0.0` result it verifies count ordering, reduced fractions,
six-place rounding and consistency of the available summaries. A
zero slope must put the intercept at the response mean. A varying
response then has R² of zero. For a constant response R² is undefined.

The reader also checks necessary conditions on the exact measurements.
In integer millionths, each sum, sum of squares and cross-product must
be an integer when it can be derived from the receipt. The sum and
sum of squares have the same parity. For example, five responses
with a mean of 1/3 would sum to 5,000,000/3 millionths, which is
impossible. For a nonzero slope with residual variation, the reader
uses the residual sum of squares divided by 1 − R² to recover the
centred response sum of squares. Multiplying by R² and dividing by
the squared slope gives the centred predictor sum of squares.
The reader checks that the response and slope labels could come
from a valid quotient. It cannot recover the original predictor
unit or establish which measurements were made.

It reconstructs the numerical core from `n`, intercept, slope, residual sum
of squares and R². This hash omits units and warnings. Always check
`sameSummary`, `unit` and `comparisonUnit` as well as `coreSHA256` and
`comparisonSHA256`. A new label can change the meaning of a slope
without changing either number. Distinct receipts establish neither
the identity of the original rows nor that the second run was a replay.
Use [full verification](#fit-the-motion-example) for those questions.

For the two Motion versions, `slope` is `2` and `comparisonSlope` is
`11/5` in m/s. The distinct digests are in the [frozen vectors](../testdata/vectors.json).
A valid difference returns `sameSummary: false`. A refusal or malformed
response exits unsuccessfully with an empty standard output stream. Run
`python3 -B tests/contract/receipt_checks.py ./litecompute` for the
controlled fault cases, then `consumer.py` as above against the service.

## Fit the Motion example

**Correct record 5** is a shortcut for the worked example. It requires
the sample permissions, original bytes, schema with seconds and metres,
and the reviewed recipe with complete pairs. For your own measurements
use **Study history → New version** to preserve the parent and review
the replacement. The [browser tests](../tests/contract/navigation_browser.py)
use five identically titled studies to check this distinction.

All paths below are relative to `/api/v1`. Preserve opaque identifiers as
received. For ordinary lists use `offset` from zero and `limit` from 1 to 200
(default 50). The `q` search accepts metadata fragments or a complete
dataset or version ID. It also recognizes complete saved record numbers
and file keys, ignoring case. Use the [record filter](#find-a-saved-acquisition)
to distinguish an acquisition from a manually entered citation.
The provider page size is separate. Use a fresh random
`Idempotency-Key` for each new mutation after pairing. A 32-character
lowercase hexadecimal random value works. Use `application/json` for
structured requests up to 1 MiB. Send only known request members.
See [compatibility and source versions](methods/compatibility.md).
The server performs further checks on types, units, design and design size.

1. `POST /datasets` with title and reviewed `rights`. Use the
   [synthetic declaration](../tests/contract/client.py) only for the matching
   example. Verify the citation, permitted use, storage, audiences and expiry
   independently for any other input. Use nonblank provenance fields and a
   calendar date in years 0001 through 9999. An optional `expires` is a
   future Unix second up to `253402300799` (end of year 9999 UTC). Omit it
   or use zero only when no expiry applies. Explicit null fields are invalid.
   Omitted sharing flags are false. Retain the response `id`.
2. `POST /datasets/{id}/drafts` with the exact [CSV](../web/examples/motion.csv)
   as bytes, its Content-Length and its lowercase SHA-256 in
   `X-Content-SHA256`. A draft has its own ID. A sample from
   `POST /drafts/{id}/inspect` with `{"format":"csv@1.0.0"}` is a proposal.
3. `PUT /drafts/{id}/schema` with the reviewed interpretation below. Wait
   for complete validation and review the counts, sample and typed digest.
   `GET /drafts/{id}` reads the current review. Use the quoted ETag from
   the successful validation, including the quotes, in `If-Match` when
   sending `{"draft":"<draft id>"}` to `POST /datasets/{id}/versions`.
   Corrections create another immutable version. Specify the previous
   version ID as `parent` and include a short `note`.

```json
{
  "format": "csv@1.0.0",
  "columns": [
    {"id": "c1", "name": "time", "type": "decimal", "unit": "s"},
    {"id": "c2", "name": "distance", "type": "decimal", "unit": "m"}
  ]
}
```

4. `GET /methods?version={id}` checks the frozen version. Each entry links
   to its request schema. `POST /versions/{id}/preview` with the
   [exact recipe](../testdata/motion.json), first setting `missing` to
   `stop`. Expect 422 and record 6. To explicitly exclude incomplete pairs,
   review the unchanged file with `complete_pairs`. Confirm 7 present,
   6 selected and 5 used. For a typed table, use the parallel
   `/versions/{id}/transforms/preview` and `/versions/{id}/transforms`
   sequence for preparation before choosing the analysis.
5. Send the identical accepted recipe to `POST /versions/{id}/jobs` with
   its preview ETag in `If-Match`. A 202 response points to a local status
   resource in `Location`. Poll `GET /jobs/{id}` at a bounded rate. A 200
   status can still describe a failed or cancelled job. Use
   `POST /jobs/{id}/cancel` to request cancellation. Check terminal state.
6. On success, read `GET /runs/{id}`. Compare `counts`, rational estimates,
   masks and digests with the [independent vectors](../testdata/vectors.json).
   Use `GET /runs/{id}/diagnostics?offset=0&limit=50` for row diagnostics
   and `GET /runs/{id}/compare?with={other}` to check the changed record.
   See [motion.py](../tests/contract/motion.py) for both versions.

### Recover a submitted calculation

If the progress page stops updating, choose **Check job**. This reads
the status of the same job. If the connection broke during submission
or the confirmation was inconsistent, first check whether the service
already accepted it.

1. Open **Library**, select the study and expand **Inspect jobs**.
2. Choose **Refresh jobs** if needed. Find the version, method and short
   job ID. **Review job** reads the latest state and submitted recipe.
3. For a queued or running job, choose **Check job** again or **Cancel
   job**. Leaving the study does not request cancellation. An older job
   opened from history updates only when you ask.
4. If the state is **Cancelling**, check again until the server reports
   a final state. The calculation can finish first. After **Succeeded**,
   use **Open saved result** to check the run ID, population and receipt.
   A saved replay is labelled **Recorded**. For a stopped analysis,
   **Review choices** opens the inputs when that method is still available.
   It starts no computation.

A REST client can list `GET /jobs?dataset={dataset}&limit=6&offset=0`.
Use the full job ID, verify the dataset, version, method and creation
time and inspect `GET /jobs/{id}`. A successful run must name that same
job. The browser also checks the submitted recipe, the 202 status and
`Location` and, for replay, the earlier result hashes. A status failure
does not tell you whether the calculation failed. Avoid submitting a
fresh request to resolve an uncertain response. See the
[interrupted browser checks](../tests/contract/jobs_browser.py).

## Read a diagnostic page

Open **Inspect diagnostic rows** and choose **Show rows**. Positions count
observations in the diagnostic file. Records count rows in the saved input
version. For example, after three incomplete observations were excluded
early in a correlation study, position 41 led to record 44. Use **Source of
a diagnostic row** and **Open input record** to see the observation. In
paired studies the first operand is the first label of the saved contrast.
The signs depend on that order, even if the second operand appears earlier
in the file. Signed ranks use differences rounded at the reviewed precision
with ties to even. For paired t tests the saved row identifies only the first
operand. Match the other visit on the unit key and visit label. Never
infer a pair from adjacency.

On a narrow screen each observation keeps its record number, labels,
values and units together. A quoted `"A\r\nB"` includes a carriage return
and a line feed. The group `"A\nB"` contains only a line feed between
the letters. The browser keeps the two groups separate. Compare those
labels with the source before combining observations. When normal scores
were calculated within each group, choose **Group shown in these plots**
to view one group at a time. Its count covers this page. The table and
list of source records still include every group on the page.

Use **Next diagnostic page** above a long table or the controls at its
end. After checking an input, **Return to diagnostic page** closes the
record explorer and moves focus back to the same control. The point
plot and the population list have their own return buttons. If you
changed pages while the input was open, the old control may be gone.
In that case focus moves to **Explore records and sources**.

For a client with `run:read` and `data:read` on this study, send
`GET /runs/{id}/diagnostics?view=page&offset=0&limit=40`. Keep all the
following checks together.

1. Match `run`, `version` and `method` to the authorized run, and `sha256`
   to `result.hashes.diagnostics`. The latter covers the complete diagnostic
   file, including line endings. Each request reads and verifies the
   complete file before returning any diagnostic rows.
2. Remove only `pageSha256` from the response. Canonicalize the rest with
   RFC 8785, encode as UTF-8 and compare its lowercase hexadecimal SHA-256
   with the removed value. This checksum detects transmission and assembly
   errors. A party that can change the page could also replace it. Use an
   authenticated connection and verify an authorized full export separately
   when checking all the underlying evidence.
3. Match the zero-based `offset` and requested `limit` (default 50,
   range 1–200). `total` counts all diagnostic rows. An offset at or past
   the end gives an empty `items` array. A nonempty page can be shorter
   than requested even before the end. At most 1 MiB of complete source
   lines including newlines is selected. Follow `nextOffset`, which must
   equal `offset` plus the number of items while more rows remain. It
   disappears at the end. Keep the same identity, digest and total.
4. Use the one-based `record` for the input lookup. For a signed-rank
   difference, `secondRecord` identifies the other visit when present.
   For example, [these visits](../tests/contract/visit_examples.py)
   link records 7 and 2 after reordering. Compare labels as exact text,
   including leading zeros and whitespace.

Omitting `view` requests the original response with only `items`. This
form returns HTTP 422 with `PAGE_LIMIT` if the byte bound would silently
shorten a page. Reduce the limit or select `view=page`. A single line that
cannot fit also prevents paging. Inspect a permitted full export instead.
Repeat parameters, unknown options and invalid ranges return HTTP 422.
[The API test](../tests/contract/overview.py) checks long labels against
the exported file, a revoked grant and the full 120,000-row model.

## Locate unusual fitted rows

For a saved exact line, least squares or HC3 run, request
`GET /runs/{id}/diagnostics/overview` with no query parameters.
This read needs both `run:read` and `data:read` across all inputs. A
summary receipt conveys no access to these positions. The service checks
the complete selection, each record ordinal and the diagnostic digest.
It does not recompute the fit. A missing historical selection or unsupported
method gives `UNAVAILABLE`. An integrity error gives no partial summary.

Check the returned `run`, `version`, `method` and `sha256` against the
run and its `result.hashes.diagnostics`. The following positions are
one-based. The first matching diagnostic wins a tie, and `ties` includes
that first record. Exact lines compare reduced fractions. Other models
use the stored binary64 numbers. Tiny numerical distinctions can change
which tied-looking record appears first.

* `peakResidual` has the greatest magnitude and retains its sign.
  `peakLeverage` and `peakCook` use the greatest defined value. When no
  Cook’s distances are defined, `cookRows` is zero and `peakCook` is null.
* `count` is the number of fitted rows. With k = min(24, count), block
  i (starting at zero) covers positions floor(i × count / k) + 1 through
  floor((i + 1) × count / k). Each block contains its signed minimum and
  maximum, the number flagged by the saved method and the first flagged
  position if one exists. A flag prompts inspection. It never deletes a row.
* Check the block endpoints in their original precision. Across the blocks,
  the largest absolute residual must be an endpoint. Count a flat block
  once. Add the ties at both endpoints when their signs differ and their
  absolute values agree. The earliest tied observation determines the
  sign and position. A comparison of rounded values can manufacture ties
  and select the wrong observation.
* Read a marked row with `GET /runs/{id}/diagnostics?view=page&offset={position-1}&limit=1`.
  Check its `record` in the input version. To [trace that observation](#trace-observations),
  use `GET /versions/{version}/records?offset={record-1}&limit=1`.
  The two offsets can differ after selection or missingness.

The service checks the review flag on each row it returns and on every row
of a complete scan. Let n count the fitted rows. In an exact line, leverage
is between 1/n and 1. A flag means leverage strictly above 4/n. For a
numerical fit, let p be the saved rank including the intercept. It must
equal the coefficient count and leave n − p positive residual degrees
of freedom. A flag means leverage above 2p/n or a defined Cook’s distance
above 4/n, or both. Equality alone never qualifies. A null distance
still allows a leverage flag. These are checks of the saved decisions.
To check the fit itself, request a fresh replay.

For corrected Motion the peak residual is −2/5 m at position 4.
Position 5 ties it in magnitude with +2/5 m. In the [two-level test](../tests/science/diagnostic_overview.py)
the greatest residual is at position 66, which came from record 68.

### Inspect a possible recording error

The [Factorial test](../tests/contract/overview_browser.py) raises the last
reading from 10 to 18 mV. Open the saved run and choose **Scan all fitted
rows**. The residual chart includes the final block, positions 115001 through
120000. Move the **Diagnostic block** slider with the arrow keys or press
End. Choose **First flag** and then **Inspect input record 120000** to see
the value 18. **Back to overview** returns focus to the chosen marker.

The fitted value also moves, so the last residual increases by slightly
less than 8 mV. Its new value is 8.9998 mV. The leverage is still 1/40000.
The **Flagged** cell says **Yes · Cook’s distance**. Its leverage is below
6/120000. The distance exceeds 4/120000.

A six-row comparison illustrates why the two checks matter. Fit an
intercept and slope with x = (0, 0, 0, 1, 2, 4) and y = (0, 0, 0, 0, 0, 1).
Row 6 has leverage 61/77. Removing the last observation would give a zero
line. The sum of squared changes in fitted values is therefore 61/77.
Divide by twice the residual variance to get a Cook’s distance of 61/8.
Both exceed 4/6. The page reports both reasons and the overview counts
the observation once.

For the derivation and the exact Cook's distance, see
[the projection calculation](../tests/science/diagnostic_overview.py).
Consult the measurement record before making a correction. A large residual
alone provides no reason to exclude that observation.

## Find changes beyond the preview

Use two `distribution@1.0.5` runs from one dataset. This example asks
how often four independent fair flips produce **more** heads than
each input. Keep `distribution` set to `binom`, `operation` to `survival`
and `parameters` to `{"n":4,"probability":0.5}`. Changing the last of
10,000 inputs from 3 to 4 changes the answer from 1/16 to zero. The
first 40 answers agree. The first complete comparison page contains
just the edit at position 10,000.

1. Send `GET /runs/{reference}/compare?with={current}&match=study`.
   Inspect `differences` in order. For these two distribution runs,
   retain `diagnosticDigests` in reference and current order.
2. Send `GET /runs/{reference}/diagnostics/changes?with={current}&offset=0&limit=50`.
   Check `runs`, `versions`, `evaluated`, `sha256`, `operation`, `distribution`
   and `unit`. Both hashes should agree with `diagnosticDigests`. Keep
   the two IDs and the reported totals fixed across pages.
3. Increase `offset` by the number of items received, stopping at `total`.
   The default limit is 50 and the accepted range is 1–200. Offset
   counts entries in the report. The one-based `record` identifies the
   position in each run's full input table, **before** the selection.
   No entity or visit is inferred. Check row order and source identities.

In the four-flip case the single item is

```json
{
  "record": 10000,
  "change": "both",
  "before": {"record": 10000, "input": 3, "value": 0.0625},
  "after": {"record": 10000, "input": 4, "value": 0, "boundary": true}
}
```

| `change` | Interpretation |
| --- | --- |
| `input` | The stored numerical input differs and the stored outputs agree. |
| `output` | Equal numerical inputs have differing output records. Check the complete calculation history. |
| `both` | Input and output differ. |
| `reference_only`, `current_only` | One run did not evaluate the position. The corresponding whole side is `null`. |
| `unresolved` | At least one shared result lacks a resolved probability or log value. No agreement or numerical difference is claimed. |

`shared` counts all common positions, including unchanged ones.
`inputChanges` and `outputChanges` count changes at shared positions.
They overlap. An unresolved position counts toward `unresolved` and can
also have a changed input. The comparison uses the saved binary64
inputs. Check original decimal spellings and typed changes separately.
A null `value` with a finite `logValue` and a range warning describes a
positive number. An exact boundary zero is tagged separately.

Both `run:read` and `data:read` must cover the complete source graphs.
The reader requires matching definitions, units, parameters, environment
and computation. A selection, missing-data policy or exploratory flag
may differ. The service verifies both graphs and memberships and scans
both diagnostic files on **every** request. It reserves execution
capacity and performs no new fit. Wait on 429. A review hold or
incompatible pair gives 422. Integrity failure withholds the page.

See [the derivations](../tests/contract/evaluation_examples.py) and
[the REST checks](../tests/contract/compare_evaluations.py) for exact
cutoffs, filtered positions, damaged files and expired access.

## Browse large collections

`GET /datasets/{id}/versions?view=summary&limit=20` returns identifiers,
the creation time, note, format, dimensions, names and units of up to five
columns. `original` indicates an attached original. `prepared` means that a
typed materialization is available, including an ordinary imported table.
A summary omits all sample rows, full profiles and lineage details. The same
access checks apply to all source datasets.

Open `GET /versions/{id}` to examine a version or use the default `view=full`
on the list. The list caps the combined encoded items at 4 MiB, allowing
one larger individual record. Even if a page is shorter than requested,
follow `nextOffset` when it appears. Use the same view and limit and set
`offset` to that value. Lists run from newest to oldest. Save immutable
version IDs for a study and refresh the list if the library changes.

## Find a saved acquisition

In **Filter local studies**, enter a **Saved Zenodo record ID** and
choose **Apply filters**. The number comes from a saved file receipt.
A title, citation or DOI alone cannot establish a file's origin.
Drafts become searchable by acquisition only after freezing. These
controls read the private catalogue and work with the provider disconnected.

On opening a match, the list of versions shows only the acquired originals
for that record. Inspect **Column review and lineage** for the source digest,
receipt and column information. **Show all versions** also lists local
changes, prepared tables and reimports. Run history, jobs and unfinished
imports always start with the whole study. Use **Runs for version** to
follow the calculations on one input.

With `catalog:read` and `data:read`, query `GET /datasets?recordId=1`
for the synthetic first record. Combine it with `format=csv` or a compatible
method to test those criteria against the same version. Dataset fields such
as title can still match the text query. Use the complete record number,
one to eighteen digits with no leading zero. The filter itself never
searches the citation or the contents of the rows.

For that study, call
`GET /datasets/{id}/versions?view=summary&recordId=1`. This list filters
on the record only. Compare `recordId` and `fileKey` on the returned
summaries with `origin` on the chosen full version. Omit the filter to
read the earlier summary shape. A row-only grant cannot apply a version
record filter. Page offsets count authorized matches. The
[contract](../tests/contract/provider_metadata.py) repeats the search
after restart with no provider transport. The
[browser exercise](../tests/contract/provider_export_browser.py)
rejects substituted record numbers and file names before opening.

## Account for a changed measurement

Compare two authorized runs using `GET /runs/{id}/compare?with={other}`.
The first run is the reference. `first` names the earliest differing
layer and `differences` lists the rest along with that layer. Inspect both
recipes and schemas before interpreting changes to estimates.

A comparison reads two saved results. After a new calculation or replay,
the browser shows the result before it requests a comparison. If that
second request returns `429`, choose **Compare runs** and pick the reference
again when the library is available. There is no need to repeat the fit
or replay. Opening a saved result leaves that choice to you. Changing
the reference clears the old explanation and discards late replies.

In **Study history**, use **Runs for version** to restrict the list or
**Show all runs** to remove that filter. **Retry history** repeats the
same page and filter after a failed read. A late page cannot replace a
newer choice. The current run and selected reference each show the
method, version and number present, selected and used. On a narrow
screen, read the selected reference below the selector before comparing.

A client listing `GET /runs?dataset={dataset}&version={version}` should
check both identifiers on each row. Omit `version` for the complete
study. When opening a row, match the run and version to that entry,
including the method, creation time and all three counts. If those
fields disagree, refresh the history before interpreting the result.
See the [keyboard and delayed-response tests](../tests/contract/navigation_browser.py).

For an exact line, compare both `estimates.slope.value` and
`estimates.intercept.value` as reduced fractions. The six-place display
can conceal a real change. In Motion, raising the last used distance from
8 to 8.000001 m moves the slope from 2/1 to 10000001/5000000 m/s.
Changing only the distance at the mean time from 4 to 5 m keeps the slope
and raises the intercept by 0.2 m. Editing the excluded observation at 6 s
leaves both estimates unchanged. `owner_browser.py` checks all three
comparisons on a narrow screen. For floating-point comparisons,
`result_browser.py` checks a quarter-unit shift near one million, equal
means with different variances and a column name containing markup.

When the two exact fits are comparable, **Compare the fitted lines** uses
`before` and `after` from the same response. The dashed line is the
reference and the solid line is the current fit. The browser intersects
their `xRange` values and evaluates each line at 101 equally spaced
positions, including both ends. Use **Home**, **End** or the arrow keys.
Only the drawing coordinates need floating point. The readout works
with reduced fractions and shows a decimal if it is exact within six
places. A change between two Kelvin readings is expressed in `deltaK`.

For the corrected Motion line subtract 2t from (11t−1)/5. The fitted
change is (t−1)/5 metres at time t in seconds. These are model values.
No observation is added. The slider makes no API requests, changes no
data and never extends either fit beyond its recorded predictor range.
No chart appears for an unchanged line, a changed unit, incompatible
definitions or a common range containing fewer than two distinct values.
See [hand calculations](../tests/science/fitted_changes.py) and
[browser checks](../tests/contract/line_browser.py) for reversed roles,
very small shifts, nearly coincident times and partial overlap.

For Assay, keep the two-sided Welch method and append
`{"column":"sample","op":"ne","value":"008"}` to `where`. This removes
one 15 mg/L measurement from group B. The mean in A stays at 11 mg/L and
the mean in B falls from 13 to 37/3 mg/L. Compare the difference, standard
error, 95% interval, degrees of freedom (5 to 3.2) and two-sided p-value.
The selection changed after looking at the data. Mark this as exploratory.
Reversing the contrast or changing the measurement unit calls for a
separate interpretation. When comparing pooled and unequal variances
on the original observations, check each set of assumptions separately.
See [comparing two variance choices](#compare-two-variance-choices).

For Factorial, increase only the final reading from 10 to 18 mV. In this
balanced design the final design row is (1, 1, 1) and each column has
squared length 120,000. All three coefficients rise by 8/120,000 mV. The
negative coefficient moves closer to zero. Open **Intervals and fit
diagnostics** to compare R², RMSE, residual degrees of freedom and the
number of flagged observations. A direction describes the estimate alone.
It does not establish a statistically detectable change. Review detailed
examples in the [browser test](../tests/contract/effects_browser.py).

`sampleEdits` contains at most 64 preview spelling or value differences
at the same position. It cannot establish whether a record was corrected.
When typed digests differ within compatible file families, `rowChanges`
compares the full inputs. The exact reader compares source positions.
The ordinary reader checks the sampling key declared in each run.
For paired analyses the browser adds `&match=study` to compare by
[unit and visit](#follow-a-visit-after-reordering) together. The basic
request without that option checks only the sampling key. Both definitions
must agree and each side must be complete, unique and exact.
The `alignment` field explains the evidence.

| Value | Basis for comparison |
| --- | --- |
| `unique` | Matched by the named key. Compare both source positions on each edit |
| `unit_visit` | Matched by the combination of `key` and `visit` in both files |
| `ordinal` | No shared key chosen. Compare positions only |
| `non_unique` | A key is missing, blank or repeated |
| `incompatible` | The two key definitions differ |
| `unverified` | The key may have been rounded, uses mixed units or a censoring convention, or belongs to a flagged preparation |

Only `unique` and `unit_visit` can establish a movement across positions.
Every other mode compares positions. The same position can refer to different
observations. Inspect the records before describing a correction. The
[matching rules](#matching-records-across-files-and-visits) explain why
a decimal cast alone cannot establish identity.

* `changed` counts each addition, removal and move once and each changed
  cell in a matched pair once. A row that moved and has two new values
  contributes three edits. Columns present on only one side can be found
  in the schemas. `skipped` identifies incompatible shared columns.
* `edits` shows the first 64 in reference order followed by additions in
  current order. Positions start at one. A null position means the row is
  absent on that side. `operation` identifies changes to row position.
  Its absence indicates a changed cell. A null cell value means missing.
* `beforeClipped` and `afterClipped` mark text prefixes of 256 Unicode
  code points. Comparison uses the complete values. `truncated` means
  further edits exist. `changed` still includes them.

See [the keyed examples](../tests/contract/compare_keys.py) for additions,
removals, repeated keys, incompatible units and matching text prefixes.

## Follow a visit after reordering

A participant appears at two visits, so the unit ID alone repeats.
Open the current saved result. Choose **Compare runs**, select a
reference and press **Compare with current**. Opening a saved result
alone leaves the reference undecided. A newly completed analysis can
still show a comparison to the last result for the same version or
its parent.

In the [four-unit example](../tests/contract/visit_examples.py), the
first visit minus the second gives differences of 1, 2, 3 and 4 m.
The correction changes the fourth difference to 0 m. The paired mean
falls from **2.5 to 1.5 m**. Open **Changed positions** to see how
the two movements and the correction were counted.

| Reference row | Current row | Change |
| ---: | ---: | --- |
| 1 | 7 | Same unit and visit, same measurement |
| 7 | 1 | Same unit and visit, new position |
| 7 | 1 | Measurement `y` changed from 5 to 1 m |

Use `GET /api/v1/runs/{reference}/compare?with={current}&match=study`
with `run:read` and `data:read` on both inputs. The paired t and signed
rank procedures must share the same unit and visit columns. Matching
uses the original typed components separately. In this example a colon
between components would merge two different visits. Numeric conversion
would also merge the distinct codes `03` and `3`.

Inspect `rowChanges.alignment` before attributing a change. For
`unit_visit`, `key` identifies the sampling unit column and `visit`
identifies the visit column. The service checks all records on both
sides, including excluded visits. An incomplete, inexact, incompatible
or repeated combination gives a position-only comparison. An edit to
the visit identifier can remove one record and add another. Review
which records actually contributed using the run membership.

Omit `match` to reproduce the original four position differences.
A change in visit order in a recipe can reverse a contrast even when
every record matches. Review that direction separately. Run the
[REST checks](../tests/contract/compare_visits.py) and
[keyboard checks](../tests/contract/visits_browser.py) with the
[development environment](maintenance/implementation.md).

## Compare counts and outcomes

Use **Compare runs** on a saved result. Select the reference and choose
**Compare with current**. Check the study choices first. Each comparison
uses the complete saved counts, independent of the record preview.
**Change choices** can make a new study run. Filtering or paging a
[result table](methods/population.md#inspect-a-long-result) cannot.

### One corrected response

Consider [20 groups of 12 observations](../tests/contract/count_changes.py).
Each starts with seven yes answers and five no answers. One correction
changes a yes to a no in the final group.

* Look at **Changed cells and denominators**. The two counts that
  changed appear first. For the last group the yes fraction falls from
  7/12 to 6/12. There are 240 eligible observations in both runs.
* Select **Column · value** under **Denominator**. The yes total across
  groups falls from 140 to 139. Each of the other 19 groups still has
  seven yes answers. Its share of all yes answers rises from 7/140 to
  7/139. Both column totals changed, so 38 unchanged counts have
  different denominators.
* In the Pearson comparison the expected yes count in every group
  falls from 7 to 139/20. The final group now has a negative residual.
  Use **Residuals** to inspect its Pearson and standardized values.
  Each reported p-value concerns independence in one table. A difference
  between those p-values does not test a difference between studies.
* For a Wilson interval with event yes, compare 140/240 with 139/240.
  Review both limits. Changing the event to no changes the question.

Labels, including spaces and case, identify the group and response.
The comparison distinguishes a label **Absent** from one result, a
cell with count zero and a fraction with **No denominator**. Reversing
the run order reverses the two sets of numbers. An exploratory selection
can change which labels are present. For missing data, compare profiles
first. Check distinct units, repeated rows, unknown keys and counts
present and missing for each column.

### When the other outcome changes

For a fixed-margin Fisher test, look at the ordered group contrast,
event **and** other outcome. The event can remain yes even when a
corrected file replaces no with deferred. For example, the two rows
[1, 1] and [1, 2] both before and after relabelling produce the same
conditional odds ratio √3. The comparison shows the changed reference
outcome and withholds a direct interpretation. Read the two studies
separately. Earlier browser versions could call this estimate unchanged
or report a change between incompatible odds. Reopen both saved runs
and compare their labels. The stored values and method are unchanged.

The [keyboard checks](../tests/contract/count_changes_browser.py)
exercise both orders, including a run on the second history page,
a zero boundary, the named reference change and omitted observations.
The API compares authorized results with `GET /runs/{id}/compare?with={other}`.
Check `before.reference` and `after.reference` as well as `event`,
`rows`, `columns` and the two recipes. A summary receipt omits those
labels and cannot establish comparability.

## Compare two exact summaries

Choose the same measurement in two **Exact summary** runs, then
**Compare runs**. The last column subtracts the reference from the
current value. Exact fractions remain visible for values that need
more than six decimal places. Compare the used and missing counts
before interpreting the change.

* In Motion, select time 0 through 5 s and choose **Use available
  values**. The five distances sum to 20 m and average 4 m. Correct
  record 5 from 8 to 9 m. The sum increases by 1 m and the mean
  increases by 0.2 m.
* Starting again from the original, keep times 1 through 4 s. The
  sum stays at 20 m. Removing the zero from the denominator raises
  the mean to 5 m. With no time filter and the original missing
  value excluded, the mean is 25/3 m. Changing only the 6 s value
  leaves the 0–5 s summary unchanged.
* In the [precision example](../tests/contract/exact_changes.py),
  all 1,000 values start at 999999999 m. Increase only the last
  reading by 0.000001 m. The mean rises by 1/1000000000 m. Both
  means round to the same binary64 value.

Read `min`, `max`, `sum` and `mean` as fractions in both estimates
returned by `GET /api/v1/runs/{id}/compare?with={other}`. Check
the declared unit, `n` and `missing`. Reversing the comparison
changes the sign of each nonzero difference. Changing the unit calls
for a separate review. The [browser test](../tests/contract/exact_changes_browser.py)
checks both orders and an edit outside the selection.

## When an exact test becomes unavailable

A point estimate can stay the same even when a test becomes ineligible.
Compare two signed-rank runs for the same four units. Each unit has
a measurement at visits A and B. The ordered differences A minus B
are 1, 2, 3 and 4 m. Correct the last A reading from 5 m to 1 m,
equal to its B reading. Confirm symmetry and round differences to
zero decimal places with half-even rounding in both recipes.

| Saved quantity | Reference | Current |
| --- | ---: | ---: |
| Complete pairs | 4 | 4 |
| Zero differences | 0 | 1 |
| Ranked pairs | 4 | 3 |
| Positive rank sum | 10 | 6 |
| Negative rank sum | 0 | 0 |
| Rank-biserial correlation | 1 | 1 |
| Two-sided p | 2/16 | Withheld |

Before the edit two of the 16 equally likely sign assignments under
the null are as extreme as the observed one. After the edit the
Wilcox rule omits a zero difference. This method requires no zeros or
ties for the exact test and at least 20 nonzero pairs for the
approximation. A withheld p-value is unavailable. It says nothing
about evidence for or against the null. Changing the rounding rule
requires a separate inspection.

In **Compare runs**, check **Rank calculations** for the calculation
used and the number of observations contributing. For independent
groups, reversing the contrast reverses which group must exceed the
other. A tie gives half credit. In the [six-observation example](../tests/contract/contrast_changes.py)
changing (1, 2, 3) to (1, 2, 4) against (4, 5, 6) raises U from
0 to 0.5 and the estimated probability from 0 to 1/18. The tie
prevents the exact calculation. With 20 observations in each group,
the approximation is available. In a 19 versus 20 comparison neither
procedure is available.

A paired t test uses all four differences, including zero. Its mean
falls from 2.5 to 1.5 m. The sample variance stays at 5/3 m². Compare
the intervals and standard errors in metres. The standardized dz
has no unit and is a point estimate. A one-sample comparison also
identifies a changed reference value. For Yuen, compare each group's
original and effective sizes and 20% trimmed mean. Each interval
describes one trimmed difference. It does not measure the effect of
changing a record.

To check the [browser exercise](../tests/contract/contrast_changes_browser.py)
in a development checkout, run
`python3 tests/contract/contrast_changes_browser.py ./litecompute`.
The REST comparison returns the two saved estimates in `before` and
`after`. Read `calculation` together with `p`, `logP`, `ties` and,
for signed ranks, `zeros` and `precision`. The declared group order
is in each recipe's `contrast`.

## Compare associations after one correction

With a saved covariance, Pearson or Spearman run open, choose **Compare
runs**. Select a reference calculated with the same method and axes.
First check the number of complete records in each run. A missing value
in any chosen column removes the row from every pair if you confirm
complete cases. The table reads the two saved matrices. Changing pages
or finding a variable leaves the underlying records alone.

Consider four measurements in seconds, (1, 2, 3, 4), and corresponding
temperatures in °C, (1, 2, 3, 4). Correct the last temperature to 3.

| Quantity | Reference | Current |
| --- | ---: | ---: |
| Sample covariance in seconds × temperature differences | 5/3 | 7/6 |
| Pearson r | 1 | 7/√55 |
| Spearman ρ | 1 | √0.9 |
| Ties beyond the first, by column | 0, 0 | 0, 1 |
| Unequal ranks | 0 | 2 |

The last two temperatures share rank 3.5. In the
[16-variable study](../tests/contract/association_changes.py) the same
edit changes 15 of 120 estimates. Search for `m15` to see all 15.
For negative rank correlations read the differences after reversing
the second ranking. Check the directions and scatter plots before
interpreting a coefficient.

A two-variable Pearson calculation can include inference when the
design meets the sampling assumptions. The perfect line has no
interval. In the corrected example the two-sided test against zero
has two degrees of freedom and p = 1 − 7/√55. These are separate
estimates. Comparing their values provides no test of change.
A coefficient can also [round to one](methods/centering.md#beyond-a-finite-squared-statistic)
without perfect alignment. Check the rounding label and log probability.

To inspect the evidence with the API, compare `before.pairs` and
`after.pairs` in `GET /api/v1/runs/{id}/compare?with={other}`.
Read `variables`, `axisUnits` and `mask` on both sides. The
[browser test](../tests/contract/association_changes_browser.py)
reads every pair in both directions and checks the effect of removing
the fourth observation.

## Compare grouped measurements and adjusted probabilities

Open a saved run, choose **Compare runs**, select the reference, then
choose **Compare with current**. Both tables read the saved estimates
and counts from `GET /api/v1/runs/{id}/compare?with={other}`. The first
ID is the reference. Reading individual changes requires access to
the data in both runs. A receipt-only grant cannot do it.

### One changed temperature

Take five readings in °C. Replace just the last, 5, with 15.

| Quantity | 1, 2, 3, 4, 5 | 1, 2, 3, 4, 15 |
| --- | ---: | ---: |
| Mean in °C | 3 | 5 |
| Sample variance in deltaC² | 2.5 | 32.5 |
| Median in °C | 3 | 3 |
| IQR in deltaC | 2 | 2 |
| Upper fence in °C | 7 | 7 |
| Readings outside the fences | 0 | 1 |

The last reading still contributes to the mean and variance. Look
under **Other quantities by group** for the quartiles and fences.
A group with a single member has an undefined sample SD. **No rows**
means there are no contributing observations on that side. A sum of
absolute temperatures is withheld.

The display matches group labels exactly. Check the quotes around
trailing spaces. When the working origin is large, read the offset
as well. For example, add 2⁵² to each of (0, 1, 2, 3), then change
the second offset from 1 to 2. The median offset changes from 1.5
to 2. The two absolute medians round to the same binary64 number.
See [quartiles with distant observations](methods/translation.md#quartiles-with-distant-observations).

### One changed test

In the [three-hypothesis example](methods/design.md#log-adjustments-by-hypothesis),
change just the second raw probability from 2⁻¹⁰⁷⁴ to 0.25. Under
Benjamini–Hochberg the first adjusted probability doubles, even though
its raw input stays put. The second adjustment becomes 0.375. The
display shows all changes to the raw or adjusted probabilities in the
declared order. Expand the remaining changes after the first twelve.
Check any supplied marginal intervals separately.

Verify the meaning and order of the rows in both source tables.
Matching hypothesis IDs alone cannot detect an incorrectly attached
label. Changing their order, dependence assumption or family calls for
separate review. A grouped comparison can include changed selections
and omissions. Both views require a matching method version, definitions,
units and numerical environment. Earlier flagged preparations and changed
transformations require a separate inspection.

Run `python3 tests/contract/summary_browser.py ./litecompute` to exercise
these [synthetic examples](../tests/contract/summary_examples.py).

## Compare three groups after a correction

Start with three independent groups of five observations, measuring
1–5, 6–10 and 11–15 m. Correct the first value of the last group
from 11 to 10 m. Its mean moves from 13 to 12.8 m. Its sample variance
rises from 2.5 to 3.7 m². One boundary between groups now contains
a tie.

| Quantity | Reference | Current |
| --- | ---: | ---: |
| Classical F with 2 and 12 degrees of freedom | 50 | 41.4023 |
| Classical η² | 0.892857 | 0.873424 |
| Welch F with 2 numerator degrees of freedom | 46.1538 | 36.3617 |
| Welch denominator degrees of freedom | 8 | 7.94166 |
| Kruskal–Wallis H | 12.5 | 12.2769 |
| Rank tie correction | 1 | 0.998214 |

These numbers are rounded for reading. The [reference calculations](../tests/contract/omnibus_changes.py)
use squared differences of group means, the two-degree F and
chi-square survival functions, and pooled rank sums. Read individual
group counts and mean intervals before interpreting the omnibus
tests. Classical η² is a point estimate. A test of all means does
not identify which pairs differ. The two [simultaneous procedures](methods/discrepancies.md)
remain unavailable.

For two runs with the same method, **Compare runs** shows both
sets of group means and marginal t intervals or both rank tests.
A group absent under its original label prevents a direct test
comparison. Inspect the group spellings first. When a common origin
is shown, compare the offsets as well as the absolute positions.
Add 2⁵² to the measurements and a difference of 0.2 is too small
to see in absolute binary64 means. The offsets from the smallest
observation are still 12 and 11.8 in the last group.

Run `python3 tests/contract/omnibus_changes_browser.py ./litecompute`
in a development checkout for the [keyboard exercise](../tests/contract/omnibus_changes_browser.py).
It also checks the variance choice below on unchanged measurements.

## Compare two variance choices

From a saved run, choose **Change choices**. If the design justifies
a second method, use the **Review** button under the design choices.
On the first switch, the form copies the variables, reference levels,
filters, missing-value policy, sampling details and family. It clears
the independence and numeric conversion confirmations. Check them
again. Pooled variance needs its own justification. Mark an unplanned
comparison as exploratory.

**Return to** restores that method's separate draft, including its
edits. Review the choices side by side before drawing a conclusion.
If you edited the JSON, **Return to form** discards those text edits
before switching. The [keyboard test](../tests/contract/variance_controls_browser.py)
checks both directions and verifies that previewing does not fit a model.
Confirm the new recipe and run it. In **Compare runs**, choose the
first result as the reference.

* For ordinary least squares and HC3 the same design can give exactly
  the same coefficients with different standard errors. Open **Both
  sets of marginal intervals** to see the classical Student t limits
  and HC3 asymptotic normal limits. A larger standard error can go
  with a narrower interval if the critical value changes. In the
  [eight-row study](methods/regression-units.md#a-calculation-with-known-answers)
  the intercept SE rises from about 0.408 to 0.471 m. Its classical
  limits are about 1.001 and 2.999 m. The HC3 limits are about
  1.076 and 2.924 m. A normal approximation can perform poorly
  with few observations. Neither estimator resolves dependence.
* In Assay, the Welch and pooled tests estimate the same group
  difference of 2 mg/L. The two standard errors are about 0.913 and
  0.966 mg/L. Both procedures happen to have five degrees of freedom
  in this example. Use pooled variance only when a common population
  variance is justified. Choosing whichever test gives a lower
  p-value biases inference.
* For one-way ANOVA, Welch weights the group means by estimated
  precision. The classical test pools the within-group variances.
  Check both denominator degrees of freedom. The group means and
  their marginal intervals are the same on this input.

The comparison uses `GET /runs/{id}/compare?with={other}`. It reads
the two stored results. No new fit runs. Both recipes must use the
same immutable version, design, observations and numerical environment.
The display recognizes the current `linear` and `hc3`, `welch` and
`student`, and `welch_anova` and `anova` method pairs. It requires
identical coefficients, contrast estimates or group summaries,
respectively, and finite uncertainty. Changing the selection, terms or units, or a run
held for review, prevents this shared display. Inspect both records
and their full-precision entries separately. The
[browser comparison tests](../tests/contract/variance_browser.py)
cover both directions, reordering, incompatible quantities and a
changed selection.

## Resume or cancel an import

In **Import a table**, select one file and review its reader, source
edition, processing and sharing permissions. Editing these choices
clears the confirmation. Before sending the file, the browser checks
capacity, hashes the local bytes and checks the confirmation again.
A new study also requires a separate request to save the metadata.

Check the library's column limit on this screen. The small profile
allows up to 128 columns before any operator reduction. A decoded schema
with a known format and too many columns returns HTTP 422 with code
`WIDTH` at `PUT /drafts/{id}/schema`. The error gives the requested and
allowed counts. An earlier valid review and its ETag remain available,
including when `Prefer: respond-async` was requested. Check the source
and the intended library before continuing.

Leaving or editing the form during those steps stops any remaining
upload request. Metadata may already have created an empty dataset.
An edit after dispatch cannot recall the original file. If the service
has already saved it, review the draft in **Library** before starting
another import. A replacement keeps its original parent and permissions.
The [timing checks](../tests/contract/consent_browser.py) pause each
step using a disposable local service.

For analysis and replay, [recover a submitted calculation](#recover-a-submitted-calculation).
An unfinished import has its own status and cancellation control.

Use `GET /datasets/{id}/drafts` to page through unexpired uploads. The list
contains source digests, sizes, expiry times and review status. Open **Library**
and select the study to see the same list under **Unfinished imports**.
The browser checks the draft ID, study, source size, digest and parent
before resuming a review. The validation state may have advanced in
the meantime. If the draft expired, go back to **Study history** to
refresh the list. **Retry versions** retries the selected page after a
failed read while other panels remain available. Opening a table checks
the version against its summary, including the displayed field names
and units. See [version selection tests](../tests/contract/version_browser.py).

The browser remembers a correction by sending the previous source version
in `X-Parent-Version` on upload. When supplied, this also pins the required
`parent` for freezing. Changing it needs a separate upload and operation key.

A draft may include `reviewed`, the Unix second of the most recent
synchronous schema submission or saved response. An asynchronous review
uses `validation.created`. These timestamps record activity, including a
failed review. They grant no approval and never replace the current ETag
or eligibility checks. Reading a draft or polling its progress does not
restart its timer. Check the list for the actual `expires` value.

Error locations, when present, are positive and one-based. The exact
`csv@1.0.0` reader numbers observations after the header and omits
`error.records` on a header fault. Older failed drafts still open without
a spurious observation zero. For the general reader, text syntax errors
can identify physical lines. Use the source spans when a quoted value
occupies several lines.

For a cancellable check, include `Prefer: respond-async` in the schema PUT.
Keep the 202 response's `validation.id` and poll its draft `Location`.
Queued reviews share the bounded queue and disk reservations with analyses.
Each principal gets one turn per rotation, in submission order within
that principal. Only one worker writes a given dataset at a time. A
waiting writer does not block another principal working on an independent
dataset. If the next eligible request needs all slots, smaller jobs wait
for it. A synchronous request can receive 429 when there is a queued
request or its target is already busy.
The service reports 0 for queued, 10 for started and 100 for a terminal
outcome. These are stage markers. Only `succeeded` with a checked table and
the same validation ID permits confirmation with the new ETag. A second
review invalidates the first, even if the new data validation fails.

Send `{"validation":"<validation id>"}` to
`POST /drafts/{id}/validation/cancel`. Check the result. A completed
review can win the race. A queued cancellation is final and a running
cancellation goes through `cancelling` to `cancelled`. No version is created
by validation. On restart, queued local owner work can resume after access
and capacity checks. Interrupted checks fail visibly. Previously granted
client authority cannot carry over. Review a failed draft and submit a new
interpretation deliberately. See the [retry and cancellation
test](../tests/contract/validation.py).

A running worker and an open export are bound to the earliest session,
source or temporary record expiry. Signing out or withdrawing access
cancels active work and releases queued reservations. A transfer can
already have bytes in flight. The server stops subsequent writes in
64 KiB chunks. Reject a short download and verify both length and SHA-256
against the manifest before use. Withdrawal cannot retract bytes already
delivered.

## Trace observations

Read the [interpretation guide](methods/interpretation.md) for ordered
field numbers, optional missing reasons and source offsets.
Open **Explore records and sources** on the analysis or result page.
Jump to an ordinal, choose an input or lookup record and select **Open
source record**. Return to the prepared version without editing a recipe.
Choose **Read one record by field** to put each value beside its type,
unit and notes. Use **Find by name, ID or unit** to search the headings.
This search ignores case and keeps the original spelling and field numbers.
Units remain case-sensitive in calculations. Switching records keeps
the field page so you can compare the same measurement. On a joined
table the source selector follows the record you choose. Closing the
field view clears its search. No additional request is needed to search
or switch between the loaded records.

In [this exercise](../tests/contract/unit_labels_browser.py), sample
`0001` has a missing concentration. The note says the measurement failed.
Sample `0002` has a concentration of 12.25 mg/L and the literal comment
`"missing"`. Both observations have the same UTC timestamp, with
different source offsets. A **Prefix only** note means the displayed
value is incomplete. Check the original before comparing identifiers.

When a page overlaps the frozen preview, the browser compares the
stored values and available source locations, missing reasons and time
offsets. It checks the displayed prefix and clipping flag for long text.
Exact CSV allows different spellings of one decimal. The saved preview
contains up to 12 rows and can be shorter for large values.

Beyond the preview, a link can be consistent with the input order,
group size and permitted positions yet refer to the wrong observation.
An ordinal or a well-formed digest alone cannot establish membership.
To verify a disputed result, [replay from the originals](#verify-locally-or-transfer)
and reconstruct any disputed groups using the steps below.

The same records are available at `GET /versions/{id}/records`. It requires
`data:read` and current permission for each ancestor.

* Use `offset` and `limit` as above. Follow `nextOffset` until omitted.
  The data worker caps one page at 2 MiB before returning the envelope.
  Values are in schema order. Integers and decimals are strings. A null
  cell is distinct from empty text. The one-based `clipped` positions mark
  text shortened to the first 256 characters for display.
* An ordinal identifies an observation within this version. `span` gives
  inclusive source lines for delimited text and JSON Lines. It gives item
  positions for a JSON array or Parquet table. A matching ordinal in a
  different version alone cannot establish the identity of a specimen.
* In prepared tables, `left` and `right` are sorted, distinct ordinals into
  the first and second pinned input versions. Follow their links in turn.
  A missing lookup contributes no right ordinal. A reshape may combine
  several rows. For a grouped value, inspect `groups` and the recorded
  step. Rebuild all preceding steps in order. Select the group by its exact
  keys and hash its increasing input ordinals, each as a base-10 integer
  followed by a single LF, including the last. Confirm the count, first
  ordinal and membership SHA-256. Treat these digests as private.
* Earlier preparations can have `lineage` set to `unavailable`. Rebuild as
  a separate version if a full mapping is needed. A new preparation records
  the submitting role, opaque client ID when applicable, pinned inputs,
  step order, unit rule, row counts and typed digest for each step. The
  first 64 affected ordinals are examples. To page through a full list,
  open **Inspect changes at each step** or request
  `GET /versions/{id}/changes?step=1&kind=excluded&offset=0&limit=50`.
  This requires row access on all ancestors. Inspect the step's `maps`
  for available kinds, counts and digests.

The record number is one-based in the input to that specific step.
`rightUnmatched` uses the lookup version. Reapply earlier steps before
using any intermediate ordinal. Only the first step and the lookup have
direct links to a saved input. A moved row does not establish that a
physical observation changed.

| Kind | Meaning |
| --- | --- |
| `changed` | New derived value, recoded label, changed magnitude or overwritten label in a conversion, or non-null value given a new type or interpretation in a cast |
| `moved` | Input position differs from position after the stable sort |
| `excluded` | Filter predicate did not return true |
| `unmatched` | No matching key on the right. An inner join excludes this record |
| `rightUnmatched` | No matching left key for this lookup record |

A null key never matches. When a duplicate prevents the requested join,
the error identifies which input and gives the first and last ordinal of
the first repeated key. The [step test](../tests/contract/changes.py)
recreates the independent sets after reversing order and filtering.
Older tables without maps require regeneration for full lists.

See the [source and membership checks](../tests/contract/ancestry.py).

## Keep a source unit column

For a [mixed measurement](methods/units.md#two-measurements-share-one-unit-column),
specify the column containing the original symbol on each row.
The preparation preview returns the conversion parameters and
`table.quality.history[].unitLabels` equal to `source` or `target`.
The target measurement's unit is always in the output schema.

```json
{
  "steps": [
    {"op":"convert","column":"near","unitColumn":"symbol","keepUnitLabels":true,"to":"m","scale":3},
    {"op":"convert","column":"far","unitColumn":"symbol","keepUnitLabels":true,"to":"m","scale":3}
  ]
}
```

* `keepUnitLabels` only applies with `unitColumn`. Supply a Boolean.
  Omitting it or choosing false replaces the label column with the
  destination unit. That option requires a dedicated label column.
  The service rejects an overwrite with `SHARED_UNIT_LABELS` while any
  other measurement is declared mixed. A single row can change label
  even when the measurement is zero or missing.
* Version and run details, lists and comparisons may carry
  `reviewUnits: true`. The affected version or an ancestor has an
  ambiguous conversion. Keep it for inspection only. Check the original
  measurement, then prepare a separate version. A target label remains
  unsuitable for a later source conversion after copying or saving it.
* These cases can return HTTP 422 with `UNIT_REVIEW` for preparation,
  analysis, replay, summary reads without data access, or export preview.
  Previous download handles are blocked. A copy already shared elsewhere
  cannot be recalled. Existing grants and access restrictions still apply.
  An earlier exact replay establishes repeatability under the earlier rules.

## Matching records across files and visits

Choose a stable identifier recorded before analysis. Keep codes such as
`01` in an ID field. Two adjacent integers, 9007199254740992 and
9007199254740993, map to the same nearest binary64 value. Each can be
unique in its own file. A join after rounding could then give the first
specimen the second specimen's result.

* Use exact fields from the original import. A cast back to decimal
  cannot restore lost digits. `MATCH_PRECISION` covers both sides of
  the join and any pivot keys, including derived fields. For safety,
  even exactly representable binary64 values and numerical reductions
  other than counts and counts of missing values are ineligible keys.
* For a join, pair fields with the same type, scale, unit and category
  definitions. Nulls never match. `JOIN_KEY` stops an attempted match on
  an empty or whitespace-only string. Other text retains its spelling.
  Review the two unmatched lists and the expected cardinality.
* For a wide pivot, every component of the identity must be present,
  nonblank and uncensored with one unit. `PIVOT_KEY` stops the preview.
  Correct from the source or explicitly filter and review the exclusion
  list. Convert measurements in different units before using them as
  keys. A missing visit can leave an empty measurement cell. Two records
  in the same cell stop with `DUPLICATE_PIVOT` and their positions.

Submit steps without `keyRule`. The service records `nonblank-exact@1`
on joins and `complete-exact@2` on pivots, in both the saved steps and
the 1.5.0 audit. Supplying the current rule still runs every check.

If `reviewKeys` is true, the earlier matching decision cannot be verified.
This includes earlier pivots, joins with a history of rounding, and
earlier text joins without proof of the nonblank check. The notice
extends through derived versions. Inspect the old records, run and
lineage. Rebuild from the original version. `KEY_REVIEW` stops new work
with those matches, including exports, receipts and replay. Old download
tickets no longer grant access. A previous exact replay shows what that
build computed. It cannot establish which participant a record belonged to.

For a study that used a key only in the analysis, inspect
`reviewSampling` in run history, the full run and the comparison.
Restricted receipts add `REVIEW_SAMPLING_KEYS` to the response warnings.
This is an advisory. The saved calculation and original transfer evidence
are preserved. Recheck the source IDs before using the result.
[Review the example](methods/population.md#present-text-and-unknown-identities)
or run the [matching cases](../tests/contract/matching.py) and
[participant cases](../tests/contract/key_names.py).

## Read an adjusted family

Join `estimates.ids`, `raw` and `adjusted` by position in the declared
hypothesis order. A row with `adjusted[i]` equal to `null` in `bh@1.0.1`
has a finite natural logarithm at `logAdjusted[i]`. Read **one** of
these values per hypothesis. No substitution of zero is valid.
For the [three-hypothesis example](methods/design.md#log-adjustments-by-hypothesis)
the arrays have the following shape, showing rounded logs for readability.

```json
{"adjusted":[null,null,1],"logAdjusted":[-744.034607,-744.034607,null]}
```

When present, `logAdjusted` has the full family length. Its ordinary
positions are null. A family with any logged adjustment has
`tail` set to `Below normal binary64 range` and a `LOG_ADJUSTED` warning.
If every adjusted probability is in the normal range, `logAdjusted` is
absent. Supplied intervals remain marginal. Keep the prescription for
dependence and the full family with the interpretation.

Full exports can carry the individual results when rights permit.
The receipt and recipe result summaries give only family size. For an
existing `bh@1.0.0` calculation, preserve the original, review the family
and request a new analysis before comparing. Replay of the retired
recipe stops.

## Reviewing grouped spread

A `group` step with any `median`, `quantile`, `iqr` or `mad`
aggregate receives `orderRule` set to `type7@2`. Omit this field on
input. The saved step and the 1.6.0 history entry both record the rule.
Steps using only counts or streaming moments have no such field.
Each requested order statistic charges one cell per present value
of its measure, including repeated requests on the same field.

If `reviewSpread` is true in version or run history, inspect the
original measurements. Earlier preparation could round a median or
quartile before using it. That can alter values, flags and later
decisions. The notice follows both sides of joins, even if a later
step removes the column. Comparisons include it on the affected side
and on the response. The service keeps the old records intact.

With that notice, `SPREAD_REVIEW` blocks new preparations, jobs,
limited receipts, exports and replay. Previously issued export handles
no longer authorize downloads. An existing copy can still contain
the old values. Choose **Review source versions** and recompute the
groups from a source without the notice. Compare the estimates and
the revised steps, then make a fresh replay.

For a direct `describe` analysis through 1.0.1, review
[the quartiles and flags](methods/translation.md#quartiles-with-distant-observations)
before choosing `describe@1.0.2`. With an unaffected input table, the
saved run stays available for inspection and export within its rights.
Jobs and replay using the retired ID stop. The replacement creates a
separate run after a new review.

## Reviewing copied fields and time offsets

When a `derive` expression is just a column reference, the new field
receives its missing reasons and any original time offsets. Either
`{"column":"stamp"}` or `{"prefix":[{"column":"stamp"}]}` names the
same source field. A `cast` to `timestamp` records the written offset
before UTC normalization. Converting that instant to the same type
again keeps the original offset. A calculated expression such as
`abs(dist)` can have a missing result without a unique source reason.
Inspect its operands in the input version.

Omit `annotationRule` on the first proposal. The reviewed recipe and
history both contain `field-annotations@1` for direct copies and
timestamp conversions. The history entry has version `1.7.0`.
Keep the returned rule if resubmitting that recipe. An unexpected
rule or a rule applied to a different operation stops the request.

A saved recipe without this assurance gets `reviewAnnotations` in
version and run history and comparisons. The notice follows descendants
and either side of a join. A matching typed digest alone cannot
establish which missing reason or offset belonged to a field. Earlier
exports do not contain a per-field proof of what survived. The service
therefore asks for review even when every visible sample value is
present. Authorized owners can inspect the earlier records.
`ANNOTATION_REVIEW` stops reuse, limited receipts, exports and replay.
A prior download handle cannot bypass the check. An unauthorized
audience still receives a generic refusal.

Choose **Review source versions** and repeat the affected steps on the
original version. Compare the original dates, the recorded offsets and
the excluded counts by reason. The [five-record example](methods/interpretation.md#copying-a-field-with-its-source-notes)
includes a combination of missing tokens and different offsets.

## Checking a selection threshold

Pass `where` values as strings, in the declared unit. For a binary64
measurement, the shortest decimal that round-trips to the stored limit
must have the same decimal value as the request. The service checks
equality, inequality, order and both inclusive interval bounds. A filter
also matters when its column is absent from the fitted model.

A preview or job with an ambiguous limit returns 422 `FILTER_PRECISION`.
The response names the column. The service never substitutes a nearby
threshold. A recovered owner job with that issue fails before dispatch.
A status request without data access receives the error code with no
column name, recipe or record numbers.

For earlier calculations check `reviewFilter` in run history, the
authorized full run and pairwise comparison. Inspect the recipe and
membership. The recorded result, hashes and transfer outcome remain
unchanged. A receipt request without row access, a new export or a
replay of the affected result returns 422 `FILTER_REVIEW`. Existing
download handles no longer authorize an export. A separately retained
file can still contain the earlier result. Recheck its study population.
See the [worked three-row example](methods/population.md#a-threshold-between-two-stored-values).

## Reviewing floating-point levels

Use `0.0` to identify either sign of zero in a floating-point event or
contrast. A choice such as `-0.0` stops with 422 `NUMERIC_LEVEL`.
A new calculation records `environment.numericLevels` as `equal-zero@1`.
A job using numeric levels also records `numericLevels` for recovery.
Restricted job status omits it along with the recipe.

Check `reviewLevels` on the run, in run history and when comparing two
results. Older calculations can require review for a `float64` group
(including visits), or a `float64` response in a frequency table,
Wilson interval, Pearson chi-square test or Fisher exact test. A
floating-point outcome used only as a measurement does not trigger
this check. See the [four observations](methods/population.md#which-zero-counts).

A request for a restricted receipt, export or replay of a flagged
calculation returns 422 `LEVEL_REVIEW`. A previously issued download
handle is denied. An older pending owner job using these levels fails
on recovery. Users with data access can still inspect the stored
answer and submit a new recipe. Recheck files already downloaded
outside the library.

## Finding every contributing record

In the result, open **Inspect all population decisions**. Choose a list
and select a record number to open its values, source and missing-value
reasons. The equivalent call is
`GET /runs/{id}/membership?kind=missing&limit=50&offset=0`.
It requires both `run:read` and `data:read` on the relevant sources.

| Kind | Record numbers in the input version |
| --- | --- |
| `selected` | Passed the selection, including incomplete records |
| `outside` | Did not pass the selection |
| `used` | Contributed to the computation |
| `missing` | Selected but omitted by the reviewed completeness rule, including incomplete pairs |

Records are numbered from one and returned in input order. `total`
counts input rows. `count` counts matches. Follow `nextOffset` until
omitted. The offset skips matches. Older general runs without a saved map
return `UNAVAILABLE`. Recompute them in a separate attempt when eligible.

The exact format stores complete lists directly. General runs store two
private bitmaps in order, selected then used. Each occupies the row count
divided by eight and rounded up. Bit zero of byte zero represents record
one. Unused high bits are zero. The coordinator checks the counts, subset
relation and ordered digests before attaching the object. For pairs,
`used` in the calculation hashes follows contrast order, while
`exclusions.pairedSet` binds the same records in ascending order.
The bitmaps remain in the library. The [membership test](../tests/contract/membership.py)
regenerates both from a synthetic study and checks restart and withdrawal.

## Reading the analysis budget

`POST /versions/{id}/preview` returns `estimate` together with the chosen
population. The estimate gives the limits for the selected method. It is
a ceiling. Actual use depends on the observations, design and platform.

| Field | Meaning |
| --- | --- |
| `memoryMiB` | Per-worker memory allowance. 320 for exact computation, 704 for general computation on small and laptop, 1536 for general computation on large |
| `bufferMiB` | Query buffer inside that allowance. Zero on the exact route. Check the installed policy for lower limits |
| `scratchBytes` | Disk allowance for the active work directory, including spill files |
| `deadlineSeconds` | Elapsed limit across calculation stages |

The coordinator, staging, saved results, file cache and journal are
separately accounted. The advertised worker memory is not a total host
size. The service checks the active disk and queue again at admission.
A successful preview does not guarantee a slot. Read the
[operator limits](operations/local.md#what-a-lower-limit-affects)
before setting resource budgets. Earlier builds showed 704 MiB for a
general calculation on the large profile even though the worker enforced
1536 MiB. Refresh the preview after an upgrade.

## Reading the preparation estimate

A preview returns `estimate` beside the table. Inspect `steps`, `joins` and
`derived` across all dependencies, including the proposed steps. Shared
ancestors count once. The maxima are 32 steps, two joins and 16 derived
columns. One pivot can add up to 128 levels within the profile width.

* `upstream` sums the recorded scalar work on existing inputs.
  `evaluations` adds a conservative estimate for the new steps. Each
  operation charges its input row count times its expression node count,
  join or group output width, stacked column count, or pivot level count.
  Other steps charge one per row. The total may reach one billion.
  `table.quality.evaluations` reports the actual count for the new steps.
* `rowsWritten` counts projected output rows across the new steps.
  `peakRows` and `peakColumns` include both inputs and the intermediates.
  Filters, pivots and inner joins may keep every row. Saving a reviewed
  subset first makes its actual size available for later estimates.
* `membershipBytes` budgets the record maps separately, using one bit per
  input row per applicable decision, padded to a byte boundary.
* `scratchBytes` reserves the profile scratch cap, including spills.
  `savedBytes` caps the new materialization. The estimate uses the larger
  of eight times the input file sizes or 24 bytes per output row plus
  eight per cell, adds 4 MiB and respects the scratch and expansion
  limits. Disk admission also retains journal headroom and the protected
  reserve. Variable-width values and ancestry can exhaust these limits.
  If the output is too large, select fewer columns and review again.

The service checks admission again before freezing. Both preview and
commit use the same estimate. The [budget tests](../tests/contract/budget.py)
exercise a shared branch, two joins and a full-width pivot.

## Verify locally or transfer

To recompute without exporting, send `{}` to
`POST /runs/{id}/replays/preview`. Check the version, recipe and environment,
then send `{}` and the review ETag to `POST /runs/{id}/replays`. Poll the
returned job. Inspect `verification`, including `cache`, `environmentChanged`,
`first` and `differences`. The estimates can match exactly across different
environments. A numerical match within tolerance has its own state. Keep
the raw differences and original run in either case.

For a Linux statistical run, look for `environment.blasTargets`. The
[recorded targets](methods/factorial.md#inspect-the-reported-library-targets)
may differ even on machines with similar CPU flags. When comparing two
stored runs, `blasTargets` lists the reference and current reports if
either exists. Within that pair, `null` means absent and `[]` means no
complete report. A summary receipt omits the environment.

During inspection or either preview, `environmentChanged` covers the
settings known before the job. A true `blasPending` means that the
statistical worker must run before its library choices are known.
An identical preview cannot establish identical execution. After
execution, `verification.environmentChanged` covers the complete
records. When they differ, new reports include `environmentDigests`
in reference and replay order. Compare the two SHA-256 values
with the corresponding canonical `environment.json` files.
A difference here alone leaves the calculation an exact match.

Read `GET /runs` as recorded history. An item with `reviewTransfer: true`
requires [another comparison of the original transfer](methods/precision.md#review-a-distribution-transfer)
before relying on its earlier verdict. The stored result is unchanged.
Current `environment.tolerances` records `countCutoffs: "exact"` and
`distributionProbabilities: "log tail"`. Discrete quantiles must agree
exactly. Compare cumulative, survival and discrete mass probabilities
below 10⁻⁸ on the natural log scale with an absolute limit of 10⁻⁶.
A positive probability cannot match zero. Continuous densities and
continuous cutoffs retain the ordinary absolute plus relative bound.

When a numerical comparison is possible, `estimates` and `diagnostics`
in the verification report give counts of changed and failed values.
`sample` contains at most 64 examples per section, including the first
failure. Row and array indices in those paths start at zero.
`diagnostics/40/value` is the value in the 41st output row. It can
correspond to a different source record after filtering or sorting.

For a transfer, send `{"mode":"full","audience":"lab"}` to
`POST /runs/{id}/exports/preview` for the synthetic example. Review every
part and size before sending the identical request to
`POST /runs/{id}/exports` with `If-Match`. Download
`GET /exports/{id}/manifest`, each `/exports/{id}/parts/{label}` and
`/exports/{id}/parts/checksums.sha256`. Verify bytes and lengths before
decoding. No label is a local path. Never execute a part. Obtain a trusted
digest independently of the transfer. The same credentials and source
permissions apply to `GET /exports/{id}/bundle`, a streamed download with
`Content-Type: application/octet-stream` and a fixed `Content-Length`. A
withdrawal can interrupt delivery. Reject any incomplete stream.

* `receipt` contains a limited `result.json` for reading only.
* `recipe` carries `recipe.json`, `result.json` and `environment.json`.
  It can reveal assumptions, labels, thresholds and identifying metadata.
  The recipient must already have equivalent authorized inputs.
* `full` adds the original sources and any separately stored typed diagnostic
  reference. Recheck permission for all rows, including excluded records.

### Include a provider file receipt

The default export omits acquisition records. To share them, send
`{"mode":"recipe","audience":"lab","fileReceipts":true}` on both the
preview and confirmation requests. This option is valid only for
`recipe` or `full`. Keep the normal permissions for that mode and
`catalog:read`. Check every source for metadata and audience rights.
A later withdrawal on either parent of a join can invalidate a download
or a retry. Review each file name and citation before confirming.

When at least one original has a recorded acquisition, the manifest
includes a `fileReceipts` array in increasing source order. Each entry
has four fields.

| Field | Interpretation |
| --- | --- |
| `source` | One-based position in `plan.sources`, counting intermediate versions too. Only an original can have a receipt. |
| `bytes` | Exact positive length of the corresponding original. |
| `sha256` | SHA-256 of the original, also present in the replay recipe. |
| `origin` | Public record ID, version DOI, file key, declared checksum and metadata digest. See `TransferOrigin` in the [schema](../web/openapi.json). |

An unlisted input has no shared acquisition evidence. Never infer that a
file was fetched from the text of a citation. The recipient checks the
source index, file metadata and payloads offline. A sender can rewrite
a declaration and its checksums. Authenticate the manifest digest
separately and check the source with its custodian when needed. An MD5
from a provider is a legacy transfer check. Use the original's SHA-256
for matching. Importing a local copy does not create a provider record
or consume a request. A comparison against an existing acquisition on
the receiving installation also checks the saved origin.

### Read an offline bundle

The bundle endpoint sends a `.lcr` file with a sequence of ASCII headers and raw
payloads. Each header is a label, one space, a positive decimal byte count
and LF, immediately followed by that many bytes. Order is `manifest.json`,
its listed parts in order and `checksums.sha256`. For a full bundle, originals
follow their version indices, then any diagnostic reference and the three
recipe-mode files. A receipt has just one listed part. Allow up to 68 listed
parts plus the manifest and checksums. The service limits new exports to
1 MiB of combined control data including room for replay fields. Check each
original and diagnostic file against `limits.source` and their total against
`limits.saved` in `/storage`. Reject unknown, repeated or reordered labels,
leading zeroes, changed bytes and trailing data.

In **Replay**, choose the bundle and enter an independently received
manifest digest if available. The reader checks canonical JSON and hashes
file slices before authorizing storage. A receipt opens for local reading.
A recipe requires a matching file for each original. Check the source
rights and authorize local processing. If an input is missing or different
the browser stops before creating any dataset. A later failure during
rebuilding may leave independently saved inputs or drafts. Inspect the
library before retrying. A full bundle uses the same validation and
approval steps with embedded inputs.

Map the decoded metadata to `manifest`, `plan`, `reference` and `environment`
in the `Replay` schema. Include the exact checksum text in `checksums`.
`POST /replays/inspect` checks the declaration for each source, available
reader versions, widths and ordered parent links before import. A derived
source needs a Parquet schema and one or two distinct earlier inputs.
Rebuild any missing
versions in source order under independently reviewed local permissions.
Use the final local `version` and, where required, the uploaded diagnostic
reference as `diagnosticDraft`. If the environment differs or library
selection is pending, the browser includes the size of any full
diagnostic reference in its storage review and saves the file as a
draft after consent. Other clients can supply the reference whenever
diagnostic rows are included. A changed diagnostic digest without
the rows cannot pass a numerical comparison.
Review `POST /replays/preview` and confirm
`POST /replays` with that ETag. The [offline client](../tests/contract/replay.py)
demonstrates this with a derived table. Review an unavailable or incomplete
reference separately. A summary alone cannot establish equality of rows.

## Connection and request capacity

The listener admits at most 64 connections per configured execution slot.
Authenticated handlers permit four ordinary requests per slot, including
incomplete uploads and active downloads. Two additional handlers are
reserved for status and two for operations such as cancellation,
withdrawal and disconnect. The health probes operate independently of
these handler limits. Keep an access-controlled gateway and its own
timeouts in front of any exposed listener.

When an HTTP handler is unavailable, expect 429 with `Retry-After` and
`CAPACITY`. No new work has been accepted. Check the existing job first.
Identical operation keys wait for each other before competing for handler
capacity. Concurrent requests can still compete for execution slots and
the job queue. A withdrawn or expired grant stops an unfinished upload
and releases its staging allowance.

## Check local activity

Use owner-only `GET /storage` to read `activity`, `alerts` and `queue`.
`restoreAgeSeconds` is null when the last restore is missing or in the
future. `methodMismatches` counts saved replays with a method difference.
`replayDifferences` counts saved verifications with state `different`.
These counters cover the catalogue. See [alert conditions](operations/local.md#review-activity-and-alerts).

Within the bounded activity window, `requests` counts completed authenticated
import, preparation, analysis, export creation and replay requests. It
includes previews and duplicate requests. `rejected` counts unsuccessful
responses. `workers` counts background attempts that reached execution.
Failures and cancellations have separate counts. Submissions and executed
jobs have separate timings. A repeated lookup of a prior submission can
increase the request count without starting another worker. Job timings
exclude the queue wait. Elapsed times are in whole milliseconds. Reading
storage or previewing cleanup contributes no event. Use the independent
provider ledger to check billable units and remaining capacity.

### Provider accounting errors

An owner can inspect `GET /api/v1/settings/providers` offline. Read
`usageKnown` before interpreting any balances. With `reason` equal
to `LEDGER` the service cannot verify usage. The response sets
`usageKnown` and `allowed` to false. Usage, capacity, local balances
and release times are empty objects. An empty balance has no numerical
meaning. The policy itself remains available. Stop all requests, keep
the catalogue and controls, and follow the [accounting recovery
guide](operations/providers.md#free-use-controls). Session disconnect
and credential removal remain available. Offline imports and replays
do not draw from a provider allowance.

## Check a public record

For a search, compare the returned page and search ID with the confirmed
request. Page one supplies the ID. A next page must advance by one and
stay within 100. Check record numbers for uniqueness and check a direct
lookup against the requested number. Reject an ambiguous attachment key,
an unexpected public field or an incompatible response. A test reports
reachability only. A response cannot authenticate an account.

For each `Record`, keep only the exact fields of the
[public contract](../web/openapi.json). Reject extra fields before
hashing. Preserve file order and the original Unicode characters.
Copy the object, replace `metadataDigest` with the empty string and
calculate SHA-256 over the UTF-8 canonical JSON of the copy. Compare
lowercase hexadecimal digits. This detects changes to the projection.
It cannot prove who sent it. Check the version DOI and license separately
and obtain a new preview before any file transfer.

`tests/contract/provider_transfer_browser.py` independently computes
the digest with Python for the restricted record schema. It tests a
replacement with a valid new digest and the wrong record number.
`tests/contract/interface.py` checks valid simulated replies and rejects
32 changes using the published schemas alone.

## Reconcile failures

Keep the key, request bytes, confirmation headers and target together in
private client state. Send an identical retry only after a transport
interruption or transient condition, with bounded delay and jitter. The
operation record lasts seven days. A duplicate may return current status,
`Idempotency-Replayed` or 410 if the artifact is gone. Cleanup preview
recomputes without writing a record. A changed intent under the same key
returns 409. An uncertain operation needs local reconciliation. Never
convert it into a new request automatically.

| Response | Client action |
| --- | --- |
| 401 / 403 / 404 | Stop. Review authentication, grants, expiry and source visibility privately. |
| 412 | Obtain a fresh preview and explicit confirmation. |
| 413 / 422 | Review size, schema, permissions or design. Inspect `error.code` and any column and record positions. |
| 429 | Respect `Retry-After` and remaining capacity. An exhausted allowance requires a later review. |
| 503 | Stop work and investigate storage, runtime or containment. |

[Provider requests](operations/providers.md) require separate, expiring
confirmation and an installation allowance. Local retries never authorize
a fresh network attempt. Never include raw requests, keys, tokens, file
contents or private error data in a report.
