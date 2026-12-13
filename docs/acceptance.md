# Development evidence

Use the Git revision of the test report for each result. A check on one machine
does not establish a platform or release claim. The baseline is the README-only
commit cd703f3. All release decisions remain open.

| Check | Evidence | Status and revision |
| --- | --- | --- |
| Exact motion and two-directory replay | make test, independent.py and browser.py, two libraries, all nine hashes, invalid precision, constant predictor, twenty retries | passed 4ece2bdd5935d282a3c3d55042ccd572b1fcf5a3 on macOS arm64 |
| Storage, formats and lineage | hostile inputs, B, D | untested |
| Inference and diagnostics | R, StRD, counterexamples and C | untested |
| HP1 scope and redaction | canary, browser, process | untested |
| HP2 credential lifecycle | isolation, revoke, restore | untested |
| HP3 shared free limits | daily and search windows | untested |
| HP4 concurrent accounting | cooldown, crash and retries | untested |
| HP5 storage pressure | retention and preservation | untested |
| HP6 small installation | offline, overload, replacement | untested |
| Packaging and recovery | builds, SBOM, restore | untested |
| Independent science, security and release | human review per revision | blocked |
| Optional components | require cleared core and individual references | blocked |
