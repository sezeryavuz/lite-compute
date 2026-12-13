# Reporting a security problem

**Confidential reporting is not configured.** GitHub private vulnerability
reporting was disabled when checked on 13 December 2026. There is no verified
alternative private address. Keep details private. Never post an exploit,
sensitive reproduction, real study, token or contact detail in an issue,
pull request, workflow log or discussion.

A repository administrator must enable and verify
[private vulnerability reports](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
before opening contributions. Once available, use **Security → Report a
vulnerability**. Include affected commit and platform, a minimal synthetic
reproduction, impact, expected boundary and any temporary containment. Omit
secrets, customer identities, real files, full logs and internal locations.

## Support and response

No released version has security support. Development revisions receive fixes
on a best-effort basis. The target after private reporting is enabled is an
acknowledgment within three working days. This is a target, without an on-call
guarantee.

The maintainer should name a response owner, restrict access to evidence, stop
the affected route, quarantine suspect outputs and determine version and
exposure scope. Disconnect compromised credentials at their issuer and in the
application. Preserve the original study. Verify restoration from a known
build and a separately trusted backup. Document affected operators, notification
and recovery before any authorized disclosure. Require an independent security
review, a synthetic regression and fresh release evidence before reopening.

An operator with control of the machine or coordinator can inspect stored
research, process memory, backups and session-only input. Use a trusted private
host, encrypted storage and separate backup keys. Keep network access restricted.
See the [security and rights review](docs/maintenance/security.md).
