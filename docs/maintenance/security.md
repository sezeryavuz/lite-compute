# Security and rights review · v1

**Inputs** are the exact source revision, public terms, synthetic adversarial
fixtures and fake canaries. **Writes** are limited to disposable test state
and a redacted findings record. An independent reviewer inspects the change
without modifying the implementation under review.

## Review a provider

1. Define each operation separately. Record the public documentation, effective
   terms, review date, audience, eligibility, charge unit, actual free quota,
   attribution, permitted storage, revocation and expiry. Keep an unknown
   route disabled. A public metadata API does not grant file reuse rights.
2. Review the fixed HTTPS host, paths, query grammar, DNS resolution, address
   policy, TLS, response size, status, retry headers and timeouts. Refuse
   redirects and links supplied by upstream responses. Require a fresh
   immutable record, selected file, license, digest and exact byte count.
3. Require explicit owner review before each send and a separate confirmation
   for a file. Resolve the strictest user, operator, provider, price and
   remaining ledger limits before dispatch. A page, retry, test and preflight
   consume their own allowances. Local settings and previews spend nothing.
4. Test the actual adapter with in-process transport fixtures. Use no live
   requests or real credentials. Check concurrent reservations, clock
   rollback, 429, expiry, cancellation, changed visibility, corrupt bytes,
   withdrawal, interrupted restart and a disabled or absent key store.
5. Inspect browser and server state, logs, URLs, exports, sandbox paths, child
   environments, crash behaviour, backups and build inputs for fake canaries
   and encoded forms. Keep keyless profiles keyless. Never enable persistent
   credentials without an independently verified key boundary.

After local setup in [implementation](implementation.md), run the following.

```sh
go test -race ./internal/runner ./internal/provider ./internal/catalog
python3 tests/contract/providers.py "$exe"
python3 tests/contract/provider_browser.py "$exe"
python3 tests/contract/consumer.py "$exe"
python3 tests/maintenance/repository.py
```

**Stop** a route on charge ambiguity, an unauthorized read, a leak,
ineffective containment, changed source rights or unsupported recovery.
Follow [the incident process](../../SECURITY.md). **Handoff** an operation
matrix with term links and expiry, test codes, ledger deltas, redaction scope
and open risks. A separate human must clear security and reuse terms.
