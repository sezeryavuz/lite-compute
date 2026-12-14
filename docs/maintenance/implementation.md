# Implementation · v1

**Inputs** are the assigned source files, reviewed interfaces and synthetic
examples. **Writes** stay in the assigned code and tests. Use ignored build
directories and a disposable library. Keep reference vectors unchanged.

## Build and test

Use a clean checkout. The following acquisition steps require separate network
access for public build inputs. Run them only after reviewing the locks and
scripts. Use a system Python 3.12 or 3.13 with venv, make, curl, tar, a C
compiler, Node for syntax checks and an installed Chrome for browser checks.

```sh
python3 -B packaging/install.py
sh tests/maintenance/tools.sh
sh tests/maintenance/go-tools.sh
python3 -B tests/science/acquire.py
sh tests/maintenance/dependencies.sh
```

Run the following development checks in a shell from the repository root.
The environment file selects the private build toolchain and disables module
fetches. Use the same shell for subsequent commands that reference `$exe`.

```sh
. tests/maintenance/env.sh
make build runtime
make check
python3 tests/contract/installation.py "$exe"
python3 tests/contract/motion.py "$exe"
python3 tests/contract/browser.py "$exe"
```

After committing, use the clean-tree checks in
[CONTRIBUTING.md](../../CONTRIBUTING.md). The reference downloads stay local.
If the machine cannot enforce confinement, record the failed probe and stop
that target. Do not add a less restrictive fallback.

## Add a parser

1. Specify the new format identifier, bytes, encoding, source locations,
   limits, null semantics, version compatibility and exceptions. Document
   the upstream license. Preserve the exact reader unchanged.
2. Start from a small synthetic table in `tests/contract/formats.py`. Freeze
   the expected types, logical rows, location spans and missing-value reasons.
   Express the same table in a supported format with the same declared schema.
3. Add a narrow dispatch in `workers/readers.py`. Inspect untrusted bytes
   only after the confinement probe. Reject undeclared nesting, oversize
   records, ambiguous dates, silent scale loss and unsupported compression
   before materialization. Never pass source names as SQL identifiers.
4. Route values through the shared converter. Keep the raw object, stable
   column IDs and original ordinals. Expose review and rejection in the UI
   and update the REST schema. Add round trips and a mutation of the last row.

```sh
python3 tests/contract/formats.py "$exe"
python3 tests/contract/transform.py "$exe"
python3 tests/contract/recovery.py "$exe"
```

**Stop** the parser on a byte mismatch, unexplained coercion, missing lineage,
sandbox failure or excess allocation. **Handoff** includes sample spans,
before and after masks, schema and unit changes, typed hashes, rejected cases,
peak usage, supported platforms and the revision requiring owner review.
