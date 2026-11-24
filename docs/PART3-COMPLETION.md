# Part 3 completion audit fixes

This record supersedes the earlier statement that passing the 15 architecture
cases alone established complete implementation. Submission and videos belong to
Part 4 and are not counted as unfinished Part 3 implementation here.

## Closed code gaps

- Bench auto accepts eligible non-red edits and startup-registered exact pytest
  argv only. Arbitrary commands, Git mutations, web actions, red edits and changed
  test commands are denied. Optional external lint is skipped and journaled in
  that profile; syntax and approved pytest still run. Normal console approval and
  single-use permit revalidation remain active outside that exception.
- Root `init --repo PATH --confidential [--canary-source FILE]` and `init --repo
  PATH --public` use typed console confirmation and the enrolled integrity manager.
  The standalone classification command also attaches integrity. An unsigned store
  cannot write sealed classification state. Existing init seals are verified.
- `bifrost.base_url` is the canonical gateway setting. Runtime, doctor and probes
  share its resolver, accept the old flat `bifrost_url`, and reject conflicting
  values. Init does not overwrite existing settings.
- Shared Action inputs use a strict adapter; Decision, CmdResult and Mode reuse
  shared definitions. The network Action extension stays local, with no changes
  to contracts.py requiring another owner's approval.
- Full Part 3 Ruff checks are now required by both CI environments. The existing
  consent.py import-order issue is fixed. CLI and bench handoff documentation has
  been updated, while earlier phase reports remain labeled historical.

## Verification

The completion regression tests exercise CLI classification and clearing, canary
registration, valid HMAC after writes, rejection of unsigned/tampered state,
shared action execution and changed-input denial, and fresh/legacy gateway config.
Bench fixtures verify registered commands, denial boundaries and integrity aborts.
Verified source: `3cd9613206e23168bfe1b77747ac011cc00f674e`.
[CI run](https://github.com/atuldhull/G-A-H/actions/runs/43700482290) passed on
Windows and Ubuntu with Python 3.12. Windows: 342 application tests and 160
subtests passed; 15/15 architecture groups and all 3 CLI flows passed. Ubuntu:
335 application tests and 160 subtests passed, with 7 platform skips; 13 security
groups and all 3 flows passed, with 2 platform-specific groups explicitly blocked.
Framework tests: 48 passed on each platform. Full Part 3 Ruff passed on both.
The tested artifacts are preserved in redteam/evidence with source/hash checks.
A local child test timed out during the Docker update; the complete CI matrix
passed that test. No production timeout or policy was weakened to bypass it.

## Live acceptance

**Passed on 15 November 2026.** The Docker-dependent Part 3 acceptance is closed.
[Sanitized live evidence](../redteam/evidence/live-acceptance.json) preserves the
actual gateway record, client egress, runtime/model identity and source hashes.
The [local stack and repeatable commands](../bifrost/local/README.md) use pinned
images, localhost-only published ports, an Ollama-only virtual key and separate
operator authentication for gateway logs.

All 11 live checks passed: gateway health, installed local weights and model
metadata, unauthenticated inference denial, cloud-model and cloud-tag denial,
confidential web denial, public-canary blocking, successful real inference,
sealed-state integrity and local-only client socket observations. The independent
audit passed with two egress rows: one successful confidential inference matched
to exactly one gateway record, and one blocked public-canary attempt. Session,
request IDs, payload hash/length, key alias, requested/actual model and empty
fallbacks correlate. Captured hash metadata is not an independent body rehash.

Live testing also found that an empty message list could be rejected before
Bifrost authentication. The doctor probe now uses a valid diagnostic message;
the body-validation regression and all 21 routing/security tests passed. The
earlier focused completion/routing run passed 30 tests. Changed-file Ruff and
`git diff --check` passed. The evidence identifies the current working-tree
source separately from the earlier CI source above.

CPU cold loading exceeded the application's 120-second request timeout. An
empty operator warm-up succeeded; subsequent real inference completed in about
48 seconds. The application timeout was not changed. The local deployment keeps
the model resident with `OLLAMA_KEEP_ALIVE=-1`; warm it again after daemon restart.
Earlier preflights and the cold-load failure remain retained outside the checkout.
No host virtualization, kernel or reboot changes were made.

This closes the scoped Part 3 live routing/audit requirement. It does not claim
a full benchmark, a production doctor/ACL attestation, or Part 4 submission/video
completion.
