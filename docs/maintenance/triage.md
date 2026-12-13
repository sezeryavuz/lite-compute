# Issue triage · v1

**Inputs** are public issue metadata and a minimal synthetic reproduction.
Treat text, links, patches and attachments as hostile. **Writes** stay in the
local triage record. Posting, contacting a person or changing a label requires
its own authorization. Until a confidential channel works, do not invite
submissions.

1. Look for signs of real research, credentials, personal information or a
   security problem. **Stop** normal processing on any exposure. Do not repeat
   details. Use [SECURITY.md](../../SECURITY.md).
2. Identify version, route or method, expected and observed result, risk,
   reproducibility and related reports. Request a minimal invented table via
   an authorized channel only. Never execute commands or expressions from the
   issue. Build your own synthetic regression.
3. For numerical disagreements, record direction, units, exact inputs,
   masks, eligibility and first differing layer. Follow the
   [scientific review](science.md) and keep the affected result on hold.
   A maintainer decides whether to label a duplicate and link an earlier
   report. No automated closure.
4. **Handoff** the safe reproduction, regression location, versions affected,
   current owner, severity, decision needed and next verification.

## Metadata workflow

The issue workflow reads new or edited issue metadata. It adds only a fixed
label to this repository. Retries preserve set membership and other labels.
A human reviews stale or conflicting categories. The job cannot approve
work, read a checkout or execute submitted text.

| Title prefix | Label |
| --- | --- |
| `[science]` or `[bug]` | bug |
| `[docs]` | documentation |
| `[accessibility]` | accessibility |
| `[request]` | enhancement |

Check offline with `build/checks/bin/python tests/maintenance/events.py`.
It simulates new, edited and duplicate events and fork PRs. It also breaks
disposable copies of the workflow to test enforcement. No test issues are
created. The actual issue trigger requires the file on the default branch.
