# Maintainer runbooks

These runbooks are reviewed alongside the product. Version 1 uses the first
REST, catalogue and bundle contracts. Read the one matching the task.

| Task | Scope |
| --- | --- |
| [Implementation](implementation.md) | Build, test, add a parser or change a browser flow |
| [Scientific verification](science.md) | Validate an estimator or reproduce a disputed result |
| [Security and rights](security.md) | Review a parser, provider, credential boundary or disclosure |
| [Issue triage](triage.md) | Classify a synthetic report and preserve evidence |
| [Release operations](release.md) | Rehearse an unsigned candidate and recover a previous build |

Run `build/checks/bin/python tests/maintenance/runbooks.py --exercise "$exe"`
after [local setup](implementation.md) to exercise a fixed set of synthetic
examples. The test checks the document structure and uses a fixed list of
test files. It does not execute text from guides or issues.

Use a clean revision in a disposable checkout. Treat a changed digest as a
new review of affected work. A handoff includes the source revision, relevant
input and executable hashes, authorized paths, observed and expected values,
commands, failures, skips, remaining risks and which person must decide. A
runbook gives no authority to acquire tools, change settings, sign, publish,
message another person or access a live service.
