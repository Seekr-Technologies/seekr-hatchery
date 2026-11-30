# Task: fix-s3-delete

**Status**: blocked (security audit finding)
**Branch**: fix-s3-delete
**Created**: 2026-11-30 09:23

## Objective

Fix sandbox S3 bulk deletion returning 403 despite successful single-object deletion and DELETE permission on the requested prefix.

## Summary

### Decision and rationale

The policy classifier did not recognize bucket-level `POST /<bucket>?delete`; with configured rules it returned no targets and the proxy rejected the request before reading its XML body. This explains the reported behavior at the code level; no live AWS probe was run.

DeleteObjects now produces a DELETE target for every XML object key. Every target must match an additive bucket/prefix rule; a single denied key rejects the entire batch before upstream contact. WRITE or bucket-level permission is not required.

### Implementation

- `src/seekr_hatchery/sidecars/s3_sidecar/policy.py`: recognize unambiguous DeleteObjects requests, including SDK `x-id`; parse standard namespaced or unnamespaced XML with optional VersionId and Quiet. Reject malformed/ambiguous structures, DTDs, unknown encodings, empty batches, and batches exceeding S3's 1,000-object limit.
- XML keys remain literal decoded XML text: do not URL-decode percent escapes or normalize key paths. Object versions use the same path-level DELETE authorization.
- `src/seekr_hatchery/sidecars/s3_sidecar/proxy.py`: buffer only bulk-delete bodies, capped at 8 MiB, validate framing, authorize before forwarding, and replay original bytes so checksum headers remain valid. Ordinary object uploads remain streaming.
- Absent rules still preserve host permissions, including upstream validation of unsupported payloads; the bulk-delete transport size limit applies regardless.
- Regression tests in `tests/sidecars/s3_sidecar/test_s3_policy.py` and `test_s3_proxy.py` cover DELETE-only access, mixed allowed/denied batches, WRITE-only rejection, versions, namespaces, literal keys, malformed XML/query shapes, and size limits.
- Updated `docs/sidecars/s3.md` and `README.md` to document bulk-delete support and limits.

### Validation and limitations

- 76 S3 tests pass; Ruff lint and formatting checks pass; diff whitespace checks pass.
- Broader suite excluding `tests/test_kubectl_sidecar.py`: 1,476 passed, 46 skipped (before the final additional unknown-encoding regression).
- Full suite crashed in unrelated kubectl TLS setup while importing native `cryptography` code: fatal `Illegal instruction` in this container. No Python assertion failures preceded that crash.
- Live sandbox/MLflow cleanup against AWS remains unverified.

### Independent security audit (requested follow-up)

- Fresh-context read-only reviewer audited exact commit `a0850b0` for authorization bypasses, XML parser risks, framing/replay issues, and resource exhaustion. Parent executed requested local probes because reviewer tools were read-only.
- **Verdict: BLOCK. Accepted P1 finding:** `policy.py` constructs the entire XML tree before validating structure/count. An authenticated client can submit `b"<Delete>" + b"<X/>" * 2_000_000 + b"</Delete>"` (8,000,017 bytes, below the cap), allocating two million nodes before rejection. Probe returned `None` in 0.521s with peak process RSS 241,832 KiB (~236 MiB; includes interpreter/import baseline). No concurrent exhaustion or OOM was attempted.
- Full-tree allocation/buffering is introduced here; unbounded inbound threading is pre-existing and amplifies concurrent exposure. Even profiles with no DELETE permission reach parsing.
- Recommended mitigation, pending approval: validate XML incrementally with strict depth/element/object/text budgets and early rejection, retain DTD rejection and byte cap, and bound concurrent buffered/parsing requests.
- No out-of-prefix deletion or arbitrary host-signing bypass was proven. Per-key authorization, literal XML keys, original-byte replay, DTD rejection, configured upstream binding, and basic framing protections were reviewed positively.
- Audit validation: 76 S3 tests passed; valid ISO-8859-1 and UTF-16 keys decode locally as expected. No live AWS, real-upstream checksum/differential validation, or concurrent exhaustion testing.
- Residual coverage gaps: S3 interpretation of unusual XML/HTTP encodings, comments/processing instructions/mixed text, unusual URL forms, bulk-specific raw-socket framing and slow-drip cases. These are unproven risks, not confirmed bypasses.
- Temporary full report: `/tmp/fix-s3-delete-security-audit.md`; durable findings and disposition are recorded here. No production code changed during the audit.
