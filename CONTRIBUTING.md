# Contributing to LiteCompute

Public intake is pending a working confidential reporting channel. Read
[SECURITY.md](SECURITY.md) before sharing a problem. For local development,
use a disposable checkout, the verified build and the
[maintainer runbooks](docs/maintenance/README.md). Work on one question per change.

## Before review

1. Reproduce the current behaviour with a synthetic input. State expected
   counts, quantities, units, error classes and tolerances before editing code.
   For numerical changes separate implementation from reference preparation.
2. Test the affected path, negative cases, fresh replay and the documented
   example. Include exact versions and failure evidence. Explain migration,
   compatibility, rights, resource and rollback effects.
3. Review every commit, removed content and original asset. Exclude data,
   tokens, traces, unredacted output, generated runtimes and machine paths.
   Limit a screenshot to a synthetic study and provide a text alternative.
4. Confirm that you can contribute original software under Apache-2.0,
   documentation and artwork under CC BY 4.0 and explicitly dedicated synthetic
   fixtures under CC0. Record source, license and attribution for other inputs.
   Exclude anything whose rights are unclear.

Numerical or eligibility changes need a new method version. Parsing, exclusion
and recipe semantics need versioned contracts and comparison evidence. Preserve
old results. The repository owner reviews changes to methods, dependencies,
instructions, workflows, credentials and migrations. Independent scientists
and security reviewers decide on their own areas. A change author cannot
clear their own numerical work. Do not merge on the strength of an automated
check alone.

## Local checks

After acquiring build and test dependencies in a clean checkout, run the
following from the project root with no provider configuration.

```sh
sh tests/maintenance/quality.sh
sh tests/maintenance/studies.sh
```

The first command builds an unsigned archive from a clean Git revision.
The second needs installed Chrome and the four separately verified statistical
standards. See [implementation](docs/maintenance/implementation.md) for setup,
quick checks during editing and platform limits.
