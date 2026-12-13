# Changelog

## Unreleased

* Added an offline browser and REST workflow for versioned tables, explicit
  exclusions, methods, receipts and fresh replay.
* Added exact decimal summaries and regression, general typed tables,
  preparation graphs, design checks and numerical diagnostics. Two simultaneous
  comparison procedures remain on [hold](docs/methods/discrepancies.md).
* Pinned [implementation versions](docs/methods/compatibility.md) for
  typed readers, preparation and numerical methods. Added missingness
  reasons, fixed UTC conversion, protected binary64 distinctions and
  separate units for temperatures and temperature differences.
* Retired distribution 1.0.0 due to underflow in extreme probabilities.
  Version 1.0.1 reports [log tails and exact boundary zeros](docs/methods/distributions.md).
* Added owner-only provider settings with shared limits, local simulation,
  withdrawal and protected export review.
* Added isolated workers, verified runtime inputs, offline bundles, a
  non-root Docker build and a local replacement and recovery rehearsal.

There is no published binary, supported production service or signed release.
See [the evidence register](docs/acceptance.md) for the scope of each check.
