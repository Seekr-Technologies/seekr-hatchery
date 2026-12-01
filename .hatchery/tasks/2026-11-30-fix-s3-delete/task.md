# Task: fix-s3-delete

**Status**: complete
**Branch**: fix-s3-delete
**Created**: 2026-11-30 09:23

## Objective

Fix sandbox S3 bulk deletion returning 403 despite successful single-object deletion and DELETE permission on the requested prefix.

## Summary

### Decision and rationale

The original classifier did not recognize bucket-level `POST /<bucket>?delete`; configured rules rejected it before XML inspection. This explains the reported behavior at the code level; live AWS/MLflow cleanup remains unverified.

Bulk deletion requires DELETE permission for every XML key, not bucket-level WRITE permission. A single denied key rejects the entire request before signing or upstream contact. Authorization is all-or-nothing: parsing may reject early, but forwarding waits for complete successful validation.

### Implementation and patterns

- `src/seekr_hatchery/sidecars/s3_sidecar/policy.py`: `request_allowed(...)` is the proxy's single authorization entry point. Ordinary requests reuse existing classification/rule evaluation. Bulk requests use private event-driven XML helpers, retaining no element tree or complete list of keys during authorization. Parser state is local to one request; no external side effects occur during policy checks.
- Validate structure at element start and authorize each completed Key immediately. Support standard S3 namespaces and unnamespaced XML, optional VersionId/Quiet, and SDK `x-id`. Reject DTDs, unknown encodings, attributes, duplicate fields, unexpected nesting/text, empty batches, and object 1,001.
- Bound Key/VersionId text to 1,024 UTF-8 bytes and Quiet to five bytes. Feed 16 KiB chunks; reject more than 64 KiB of consecutive event-free chunks to bound parser buffering for unfinished tags/attributes/comments (bounded chunk read-ahead applies).
- XML keys remain decoded XML text: never URL-decode percent escapes or normalize paths. Versions use the same path-level DELETE authorization.
- `src/seekr_hatchery/sidecars/s3_sidecar/proxy.py`: bulk bodies remain buffered up to 8 MiB, framing-checked, and replayed unchanged so checksum headers remain valid. Incremental parsing does not mean incremental forwarding. Ordinary uploads still stream.
- Absent rules preserve host permissions and upstream validation; empty rules deny without XML parsing. The bulk transport byte limit applies regardless.
- Contract tests live in `tests/sidecars/s3_sidecar/test_s3_policy.py` and `test_s3_proxy.py`. Coverage includes permission combinations, encoded/literal keys, namespaces, versions, malformed suffixes, adversarial element counts/nesting/attributes/comments, early denial, maximum batch/key sizes, parser allocation bounds, and no upstream contact on rejection.
- Updated `README.md` and `docs/sidecars/s3.md`.

### Security audit and remediation

An independent read-only audit of initial commit `a0850b0` found a P1 availability issue: the initial full-tree XML parser allocated all nodes before checking shape/count. The 8,000,017-byte payload `b"<Delete>" + b"<X/>" * 2_000_000 + b"</Delete>"` was rejected only after building two million elements: 0.521s, peak process RSS 241,832 KiB (~236 MiB).

User approved scoped remediation using incremental validation and immediate denial; concurrency controls were explicitly excluded. The same probe now rejects the first invalid element in 0.000192s with peak process RSS 61,572 KiB (~60 MiB). These RSS values include interpreter/import/input overhead, not isolated parser allocation. Adversarial tests separately assert parser allocations below 4 MiB.

A fresh read-only re-review inspected the mitigation diff and tests: **OK with notes**, original amplification resolved, no concrete authorization/XML-validation regression identified. Parent executed tests/probes; reviewers inspected evidence but had no execution tools. No out-of-prefix deletion or arbitrary host-signing bypass was proven.

### Validation and residual risks

- 102 S3 tests pass; repository Ruff lint, changed-file formatting, and diff whitespace checks pass.
- Broader suite excluding `tests/test_kubectl_sidecar.py`: 1,503 passed, 46 skipped.
- Earlier full-suite run crashed in unrelated kubectl TLS setup importing native `cryptography`: fatal `Illegal instruction` in this container.
- Raw bodies still consume up to 8 MiB each before authorization. Concurrent buffering, thread/connection counts, and slow-drip clients remain availability risks; no aggregate admission limit was added. No concurrent exhaustion/OOM test was attempted.
- Live AWS checksum acceptance, MLflow cleanup, and XML interpretation equivalence remain unverified. Dedicated differential tests for comments/processing instructions within keys, CDATA/reference combinations, and line-ending normalization remain gaps, not proven bypasses.
- Temporary detailed reports: `/tmp/fix-s3-delete-security-audit.md` and `/tmp/fix-s3-delete-incremental-review.md`. Durable findings, decisions, and limitations are recorded above.
