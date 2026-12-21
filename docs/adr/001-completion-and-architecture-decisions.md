# ADR 001: Completion & Architecture Decisions for `claim_orchestrator`

- **Status:** Accepted
- **Date:** 2026-12-22
- **Scope:** Production hardening of the Multi-Modal Evidence Review pipeline and legacy retrieval baseline.

## Context

`claim_orchestrator` began as a hackathon starter and evolved into a multi-modal insurance damage claim reviewer. A forensic audit (`docs/COMPLETION_AUDIT.md`) revealed:
- A broken editable install after renaming `hackerrank_orchestrator` to `claim_orchestrator`.
- Missing `groq` runtime dependency in `code/requirements.txt`.
- Drift between root `configs/prompts/` and `code/configs/prompts/` (including an invalid enum `broken_screen` in the root few-shot prompt).
- No offline-first deterministic vision provider, typed timeout/upstream exceptions, or bounded transient retries.
- Missing path-traversal protection and hard file-size cap on image ingestion.
- Non-atomic CSV checkpointing, silent resume exception swallowing, no structured JSON logging, and no append-only decision audit trail.

## Decisions

1. **Offline-first deterministic provider (`OfflineVisionProvider`):**
   - Added `--offline` CLI flags and `ORCH_OFFLINE=true` support so the full pipeline, CI, and tests run with zero external API keys.
   - Offline mode validates image readability/size and emits conservative `not_enough_information` verdicts flagged for `manual_review_required` rather than fabricating visual damage assessments.
2. **Typed provider exceptions & bounded retries:**
   - Added `ProviderTimeoutError` and `ProviderUpstreamError` subclasses of `VisionProviderError` (and `ProviderError` for the legacy text layer).
   - `SequentialVisionRouter` retries transient timeouts/429/5xx errors up to `ORCH_VISION_MAX_RETRIES` times with backoff before failing over to the next provider, using explicit client timeouts (`max_retries=0` on underlying SDKs to avoid nested hidden retries).
3. **Strict path & image safety:**
   - Added `validate_relative_image_path` and `resolve_safe_image_path` rejecting `../` traversal, null bytes, remote URLs, absolute paths, symlink escapes, and unsupported extensions.
   - Enforced a 25 MB hard file-size cap (`MAX_IMAGE_FILE_BYTES`) alongside the existing 2 MB LANCZOS downscaling threshold.
4. **Atomic persistence & append-only audit trail:**
   - Replaced direct CSV overwrites with temp-file + `fsync` + `os.replace` atomic writes (`write_csv_atomic`, `write_text_atomic`).
   - Added `observability.py` with `AuditTrail` (`audit_trail.jsonl`) and secret-redacted `StructuredLogger` correlated by per-row `trace_id`.
5. **Deterministic verification gate (`verify_claim_output`):**
   - Every row passes through a pure-Python check enforcing allowed enums, valid `supporting_image_ids`, blocked-path escalation, and status/severity invariants, recording any adjustments in `audit_trail.jsonl`.
6. **Lean stdlib-first footprint:**
   - Rejected introducing Redis, Celery, Kafka, or a new web frontend; the repo is a CLI batch/pipeline tool where TOML contracts + atomic CSV/JSONL artifacts already satisfy persistence and reproducibility.

## Rejected Alternatives

- **Using an LLM to run the verification gate:** Rejected because exact enum clamping, ID allow-list checks, and invariant enforcement are deterministic and cheaper/safer in pure Python.
- **Fabricating mock visual damage labels in offline mode:** Rejected because pretending to see image defects without a vision model would violate the repo's "never hallucinate unsupported evidence" invariant.
- **Removing the legacy text-retrieval baseline:** Rejected because `examples/demo_challenge/` and its tests remain part of the repo's documented CLI surface (`hko demo`, `hko inspect`).

## Known Limitations

- Free-tier API quotas and rate limits still govern live throughput and latency (~20 min for 44 rows with conservative delays).
- Offline mode cannot visually adjudicate damage; it validates files, context, policy rules, schemas, and audit trails end-to-end.
- Single source of truth: duplicate `code/src/` and `code/configs/` copies were removed; `code/main.py` and `code/evaluation/*` import directly from the installed `claim_orchestrator` package and use root `configs/prompts/`.

