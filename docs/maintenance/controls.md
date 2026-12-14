# Repository controls

## Validation on a branch

[Validation](../../.github/workflows/checks.yml) runs on development pushes,
main pushes, pull requests and reusable calls. The six mandatory jobs
use standard ephemeral Ubuntu runners. No path filters exempt workflow or
dependency changes. Checkout actions are pinned to a reviewed full commit,
with credential persistence off. No secret, cache, upload, release key,
self-hosted runner or privileged PR event is needed. The result
`LiteCompute required` checks all six outcomes including missing,
cancelled and skipped jobs. See
[GitHub workflow dependencies](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idneeds)
and [secure use](https://docs.github.com/en/actions/reference/security/secure-use).

Distinguish the source head reported by the run API from the revision
in the checkout step. On a push require the reviewed commit itself.
On a pull request record the actual test merge, both parents and its
tree. If it differs from the approved tree, inspect the difference
before drawing any conclusions about that build. See the [example
comparison](../evidence/disconnected.md#three-disconnected-services-on-standard-runners).
The archive and executable include the checkout revision.

Only the separate issue job has `issues: write`. It runs a fixed script from
the default branch with no checkout. See [triage](triage.md). The tag workflow
requires a platform-verified signed annotated tag and reruns validation
read-only. It grants no signing or publication rights.

The [development push](https://github.com/sezeryavuz/lite-compute/actions/runs/49126863736)
and [incoming change](https://github.com/sezeryavuz/lite-compute/actions/runs/49126867769)
for `dc4e9a0` each produced **Source and offline package**, **Scientific and
browser contracts**, **Disconnected container rehearsal** and **LiteCompute
required**. Both aggregates and all six prerequisites concluded successfully.
A [prior run](https://github.com/sezeryavuz/lite-compute/actions/runs/49126288060)
failed the aggregate on two failed prerequisites. No artifacts were uploaded.

The three-job evidence above predates the split of the numerical suite.
The longest study job on [this development revision](https://github.com/sezeryavuz/lite-compute/actions/runs/49174424820)
ran for 25 minutes and 16 seconds. A separate **Numerical reference
contracts** job now keeps those experiments on a fresh runner. All
mandatory jobs retain their original time limits.

At [050a1eb](https://github.com/sezeryavuz/lite-compute/actions/runs/49190803239/job/151325228951)
that numerical job took 28 minutes and 42 seconds of its 30-minute
allocation. **Distribution reference contracts** now runs the tail,
cutoff and distribution replay cases separately. It reads its fixed
reference tables from the checkout. The other numerical job uses the
hash-checked external reference inputs for estimates and models.

At [4d0ffe1](https://github.com/sezeryavuz/lite-compute/actions/runs/49286624038/job/151642877301)
the combined study and browser job took 27 minutes and 6 seconds of its
30 minutes. **Scientific and REST contracts** and **Browser contracts**
now run separately. Each starts from its own checkout and installation.
Both are mandatory. No job shares a writable cache or check output.

After [setup](../../CONTRIBUTING.md), use
`sh tests/maintenance/studies.sh GROUP` to repeat a group locally.

| Group | Coverage |
| --- | --- |
| `rest` | Workflows, scientific studies, contract, grants, storage and recovery |
| `browser` | Embedded interface, keyboard, disclosures and offline replay |
| `estimators` | Reference estimates, models, transformations and limits |
| `distributions` | Probability, tails, cutoffs and numerical replay |
| `studies` | REST and browser groups |
| `numerics` | Estimator and distribution groups |
| `all` or no argument | All four groups |

The [dispatcher test](../../tests/maintenance/suites.py) checks complete
coverage and propagates a deliberate failure in each group. Check all
six prerequisites on the proposed head before relying on the aggregate.
Confirm new names on GitHub before changing any rules.

## Administrator actions still required

1. Verify a confidential security channel. Keep the default token read-only,
   disable workflow approval of pull requests, keep first-time contributor
   approval for untrusted runs and avoid sending secrets or write tokens
   to forks. Review changes to workflows before approving a run.
2. After a successful trial against the exact commit, confirm the check name
   and GitHub Actions source in the checks UI. Select the aggregate only when
   it is consistently emitted. Use a ruleset for main requiring a PR, current
   checks, resolved conversations and protection against deletion and force
   pushes. Test in evaluation mode if available.
3. Use [code ownership](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners)
   for routing. A sole maintainer cannot approve their own PR. Until a second
   qualified person is available, avoid an impossible mandatory owner review
   count. Require documented independent decisions for sensitive changes
   before release. Keep an audited emergency recovery path with a human owner.
4. Protect version tags against unauthorized creation, update and deletion.
   Require independently reviewed signing and distribution controls before
   enabling them. Leave deployment integrations and PR previews disconnected.

These are recommendations. A workflow committed on a development branch
does not enforce a repository rule or establish a successful hosted check.

## Updating dependencies

Review advisories before each candidate and at least monthly during active
maintenance. Assign an owner and isolate each upgrade in a separate PR.
Verify upstream source, release signature or authenticated digest, licenses,
bundled libraries, target architecture, toolchain and transitive changes.
Rebuild from fresh roots. Rerun numerical, security, replay, size and
recovery checks, including unaffected methods. Changes to exact parsing,
estimation or exclusion behaviour need a new contract, retained old evidence
and a comparison note. Never accept new golden output automatically.
Document the previous lock set and rollback path. No updater can merge or
approve these decisions.
