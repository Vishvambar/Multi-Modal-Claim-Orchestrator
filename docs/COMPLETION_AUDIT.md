# Completion Audit — `claim_orchestrator`

Audit date: 2026-12-22
Repository root: `/home/vishvambar/Desktop/Projects/3. claim_orchestrator`
Baseline commit: `955c020` (`Refactor: rename to claim_orchestrator and remove test context for portfolio`)

---

## 1. Reconstructed End Goal

`claim_orchestrator` is a terminal-first, contract-driven, **image-first Multi-Modal Evidence Review pipeline** (plus a preserved legacy text-retrieval baseline for `examples/demo_challenge/`).

Given a TOML contract and a claim dataset (`claims.csv`, `user_history.csv`, `evidence_requirements.csv`, and local image files under `images/`), the system must:

1. Validate the input row and resolve/sanitize every referenced image path safely (blocking path traversal, invalid extensions, and oversized files).
2. Extract structured claim intent (`issue_type_guess`, `object_part_guess`) from the `user_claim` conversation using deterministic Python heuristics.
3. Join `user_history.csv` (as risk context only — never overriding clear visual evidence) and retrieve the top relevant minimum evidence checklist items from `evidence_requirements.csv`.
4. Preprocess images (magic-byte MIME detection, AVIF/unsupported→JPEG conversion cached in `.orchestrate_image_cache/`, LANCZOS downscaling when > 2 MB).
5. Run visual evidence review through a **Provider Interface** supporting:
   - Offline deterministic mode (`offline` / `mock` — zero API keys required)
   - Live sequential failover (`groq_llama` → `gemini` → `github_models` → `openrouter` → `groq_qwen`) with explicit timeouts, bounded retries, typed exceptions (`ProviderTimeoutError`, `ProviderUpstreamError`), `<think>` stripping, and brace-counting JSON extraction.
6. Run deterministic **post-processing & verification gate** enforcing every allowed enum, business invariant (`valid_image=false` or `evidence_standard_met=false` → `claim_status=not_enough_information`, `severity=unknown`; explicit `supporting_image_ids` requirement; conservative fallback on failure).
7. Preserve raw inputs immutably, write `output.csv` atomically with per-row checkpointing and safe resume, emit an append-only `audit_trail.jsonl` + structured JSON logs with `trace_id`, generate `manifest.json`, `claim_reviews.jsonl`, `run_transcript.md`, and update `evaluation/evaluation_report.md`.
8. Provide a set-aware evaluator (`evaluate-claims`) comparing predictions against labeled `sample_claims.csv` across all 14 required columns.

### ASCII Data-Flow Diagram

```text
+-----------------------------------------------------------------------+
| Inputs (Immutable Raw Data)                                           |
|  claims.csv | user_history.csv | evidence_requirements.csv | images/  |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 1: Intake & Safe Path Validation                                |
|  - Validate TOML contract (14 required columns, allowed enums)        |
|  - Validate row identity columns & resume checkpoint (atomic CSV)     |
|  - Resolve image paths inside images_base_dir (block ../ traversal)   |
|  - Enforce max_images_per_row & hard max file size cap (25 MB)        |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 2: Deterministic Extraction & Context Enrichment                |
|  - Parse user_claim -> issue_type_guess, object_part_guess            |
|  - Join user_history.csv -> risk context flags only                   |
|  - Score & filter top-5 evidence_requirements.csv rules               |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 3: Image Preprocessing (image_utils.py)                         |
|  - Magic-byte MIME detection (JPEG/PNG/WEBP/GIF/AVIF)                 |
|  - AVIF -> JPEG cache in .orchestrate_image_cache/                    |
|  - Auto-downscale > 2 MB to 1024x1024 (LANCZOS, q=85)                 |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 4: Vision Review via Provider Interface (vision_failover.py)    |
|  - Offline mode: deterministic OfflineVisionProvider (zero API keys)  |
|  - Live mode: SequentialVisionRouter (timeouts + bounded retries)     |
|    groq_llama -> gemini -> github_models -> openrouter -> groq_qwen   |
|  - Typed errors: ProviderTimeoutError / ProviderUpstreamError         |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 5: Deterministic Normalization & Verification Gate              |
|  - Enum allow-list clamping + synonym normalization                   |
|  - Business invariants (invalid/insufficient -> not_enough_info)      |
|  - Supporting image ID allow-list check against row image_ids         |
|  - Rule-based verify check (contract, IDs, risk flags, severity)      |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 6: Immutable Persistence, Audit Trail & Evaluation              |
|  - Atomic checkpoint output.csv (tmp + os.replace)                    |
|  - Append-only audit_trail.jsonl (trace_id, stage, latency_ms, etc.)  |
|  - Structured JSON logs (secret-redacted)                             |
|  - manifest.json, claim_reviews.jsonl, run_transcript.md              |
|  - Optional sample evaluation (evaluation.json, evaluation_report.md) |
+-----------------------------------------------------------------------+
```

---

## 2. Module-by-Module Forensic Matrix

| Module / File | Intended Role | Current Status | Exact Line Citations & Gaps Found |
| --- | --- | --- | --- |
| `pyproject.toml` | Package build & editable install config | **PARTIAL** | Lines 6-19: package renamed to `claim-orchestrator-starter`, but editable install in `venv` still pointed to `/home/vishvambar/Desktop/hackerrank_orchestrator` (`ModuleNotFoundError: claim_orchestrator`). |
| `code/requirements.txt` | Runtime deps for `code/` entrypoint | **BUGGY** | Lines 1-3: missing `groq` even though `vision_failover.py:362` imports `from groq import Groq`. |
| `.env.example` | Root env var reference | **PARTIAL** | Lines 1-7: missing all multimodal env vars (`GEMINI_API_KEY`, `GITHUB_TOKEN`, `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `ORCH_PROVIDER_ORDER`, `ORCH_OFFLINE`, etc.). |
| `code/.env.example` | Multimodal env var reference | **PARTIAL** | Missing `ORCH_OFFLINE`, `GROQ_MODEL`, `GROQ_QWEN_MODEL`, `ORCH_IMAGE_DETAIL`, `ORCH_USE_FEW_SHOT`, `ORCH_ASSUMED_*`. |
| `src/claim_orchestrator/__init__.py` | Package marker | **DONE** | Exports package cleanly. |
| `src/claim_orchestrator/__main__.py` | `python -m claim_orchestrator` entrypoint | **DONE** | Delegates to `cli.main()`. |
| `src/claim_orchestrator/cli.py` | CLI (`demo`, `run`, `run-claims`, `inspect`, `evaluate`, `evaluate-claims`, `kickoff`) | **PARTIAL** | Lines 29-34: `run-claims` lacks `--offline` flag and `audit_trail` option. |
| `src/claim_orchestrator/contracts.py` | Legacy challenge contract loader & dataclasses | **DONE** | Typed dataclasses (`OutputField`, `PromptPaths`, `RetrievalSettings`, `EscalationSettings`, `ChallengeContract`, `Chunk`, `RetrievalHit`, `RunSummary`). |
| `src/claim_orchestrator/claim_review_config.py` | Multimodal TOML contract loader & validator | **DONE** | Validates all 14 `REQUIRED_COLUMNS` and rejects duplicate columns. |
| `src/claim_orchestrator/image_utils.py` | Image path parsing, MIME detection, AVIF/resize normalization, base64 payload builder | **BUGGY** | No path traversal validation (`../`), no hard max file size cap (25 MB), `guess_mime_type` reads full file only for magic bytes (fine) but `normalize_image_for_api` doesn't guard against corrupt/unreadable image files cleanly or path escape. Line 107: inserts `"Image ID: ..."` text block before `image_url`, breaking `tests/test_image_utils.py:35`. |
| `src/claim_orchestrator/multimodal_helpers.py` | Deterministic claim parser, evidence-req filter, user history risk flags | **PARTIAL** | `parse_claim_issue_type` / `parse_object_part` work; `history_risk_flags` lines 173-196 omits `manual_review_required` unless explicitly in `history_flags` (diverges from `tests/test_multimodal_helpers.py:43`). |
| `src/claim_orchestrator/multimodal_evaluation.py` | Set-aware CSV evaluator | **DONE** | Compares scalar + order-independent semicolon sets and reports row identity mismatches. |
| `src/claim_orchestrator/vision_failover.py` | Multimodal Provider Interface, failover router, JSON parser | **BUGGY** | Missing typed `ProviderTimeoutError` / `ProviderUpstreamError`; missing deterministic offline/mock vision provider (`ORCH_OFFLINE`); lines 560-571 hardcode Groq models instead of reading `GROQ_MODEL` / `GROQ_QWEN_MODEL`; `GroqVisionProvider` doesn't honor `image_detail` or retry transient errors; `OpenAICompatibleVisionProvider` / `GeminiVisionProvider` don't retry transient timeouts/429/503; line 523 silently swallows `json.JSONDecodeError` (`pass`) without comment/fallback trace; `max_images_per_row` not enforced. |
| `src/claim_orchestrator/claim_review_pipeline.py` | End-to-end multimodal orchestration pipeline | **BUGGY** | Line 107: silent `except Exception: return []` in `_load_resume_rows`; non-atomic CSV writes (lines 83-88); no path traversal rejection in `_resolve_image_paths` (lines 125-146); `config.vision.max_images_per_row` unused; `multimodal_verify.md` hashed (line 863) but no deterministic verification stage executes; no structured JSON logging or `audit_trail.jsonl`; `row_delay_seconds` sleeps even in offline mode. |
| `src/claim_orchestrator/observability.py` | Structured JSON logger + append-only `AuditTrail` | **MISSING** | Does not exist yet. |
| `src/claim_orchestrator/llm.py` | Legacy text-only provider layer | **PARTIAL** | Missing typed `ProviderTimeoutError` / `ProviderUpstreamError` subclasses; lines 147, 187, 270 catch broad `Exception` without classifying timeout vs upstream error. |
| `src/claim_orchestrator/pipeline.py` | Legacy text retrieval pipeline | **PARTIAL** | Lines 183, 191, 211: `contract_file.relative_to(root)` crashes with `ValueError` if contract path is outside repo root (e.g., `/tmp/`). |
| `src/claim_orchestrator/corpus.py` | Legacy corpus loader | **DONE** | Loads text files cleanly into chunks. |
| `src/claim_orchestrator/retrieval.py` | Deterministic BM25-like lexical index | **DONE** | Clean stdlib implementation. |
| `src/claim_orchestrator/rules.py` | Legacy rule-based escalation & normalization | **DONE** | Pure deterministic logic. |
| `src/claim_orchestrator/prompts.py` | Prompt loader & message builder | **DONE** | Reads markdown templates cleanly. |
| `src/claim_orchestrator/evaluation.py` | Legacy CSV evaluator | **DONE** | Normalized field comparison by ID column. |
| `src/claim_orchestrator/artifacts.py` | Run directory & artifact writers | **PARTIAL** | Missing atomic file write helper (`write_text_atomic` / `write_csv_atomic`). |
| `src/claim_orchestrator/utils.py` | Path resolution, hashing, env loading, redaction | **DONE** | Clean utilities; `redact_secrets` can also cover Bearer/API-key patterns. |
| `configs/prompts/multimodal_*.md` vs `code/configs/prompts/multimodal_*.md` | Prompt templates | **BUGGY** | Drifted! `code/configs/prompts/multimodal_system.md` and `multimodal_review.md` lack prompt-injection defense and consistency instructions; root `configs/prompts/multimodal_few_shot.md:10` uses invalid enum `"broken_screen"` instead of allowed `issue_type` values. |
| `code/main.py` & `code/evaluation/main.py` & `code/evaluation/experiment_loop.py` | Standalone `code/` entrypoints | **PARTIAL** | Missing `--offline` flag; `code/main.py` hardcodes `ORCH_ROW_DELAY_SECONDS` behavior without offline shortcut; `code/src/claim_orchestrator` needs to stay synced with `src/claim_orchestrator`. |
| `tests/*.py` (6 files) | Automated test suite | **BUGGY** | Without `PYTHONPATH=src`, all 6 fail to import; with `PYTHONPATH=src`, 2 fail (`test_image_utils.py:35`, `test_multimodal_helpers.py:43`). Missing integration, failure-mode, path-traversal, timeout, idempotency, offline smoke, and CLI tests. |
| `Dockerfile` | Reproducible CPU container build | **MISSING** | Does not exist. |
| `.github/workflows/ci.yml` | Automated lint/compile/test CI workflow | **MISSING** | Does not exist. |
| `docs/adr/001-completion-and-architecture-decisions.md` | Architecture Decision Record | **MISSING** | Does not exist. |
| `docs/sample_smoke_output.json` | Verified offline smoke run artifact | **MISSING** | Does not exist. |
| `README.md` | Project documentation | **PARTIAL** | Outdated references to `code.zip`/submission/free-tier-only workflow; missing offline mode docs, updated architecture diagram, sample JSON I/O, and honest failure modes. |

---

## 3. Real Bugs, Concurrency & Security Audit

1. **Broken editable install (`venv` import failure):** `pip list` shows `hackerrank-orchestrator-starter 0.1.0 -> /home/vishvambar/Desktop/hackerrank_orchestrator` (non-existent path). Running `./venv/bin/python -m unittest discover -s tests` fails with `ModuleNotFoundError: No module named 'claim_orchestrator'`.
2. **Missing runtime dependency in `code/requirements.txt`:** `groq` is imported at runtime by `GroqVisionProvider` (`vision_failover.py:362`) but omitted from `code/requirements.txt`.
3. **2 failing unit tests:**
   - `tests/test_image_utils.py:35` asserts `content[1]["type"] == "image_url"`, failing because `image_utils.py:107` inserts an `"Image ID: ..."` text block before each image.
   - `tests/test_multimodal_helpers.py:43` asserts `"manual_review_required"` is present when `past_claim_count=7`, `last_90_days_claim_count=3`, `manual_review_claim=1`, `history_flags="repeat claimant"`, whereas `multimodal_helpers.py:173-196` intentionally only emits `user_history_risk` unless `history_flags` explicitly asks for `manual_review_required`.
4. **Path traversal risk in `_resolve_image_paths` (`claim_review_pipeline.py:125-146`):** Unvalidated `image_paths` entries like `../../etc/passwd` or arbitrary absolute paths are joined with `base_dir` and passed to `normalize_image_for_api` and base64-encoded into API payloads.
5. **Unbounded image file size:** `normalize_image_for_api` (`image_utils.py:47-89`) downscales files > 2 MB, which reads arbitrarily large files into memory for hashing (`path.read_bytes()`) with no hard upper size limit (e.g., 25 MB).
6. **Non-atomic checkpointing (`claim_review_pipeline.py:83-88`, `804-808`):** Direct overwrite of `output.csv` risks partial/corrupted CSV if interrupted mid-write, breaking resume.
7. **Silent exception swallowing (`claim_review_pipeline.py:107`):** `_load_resume_rows` uses `except Exception: return []`, hiding corrupt CSV/permission errors with zero log signal.
8. **Missing typed provider exceptions & bounded transient retries (`vision_failover.py`, `llm.py`):** No `ProviderTimeoutError` or `ProviderUpstreamError`; transient network timeouts and HTTP `429`/`502`/`503`/`504` are flattened into generic `VisionProviderError`.
9. **Hardcoded Groq model names (`vision_failover.py:560-571`):** Ignores `GROQ_MODEL` env var (and has no `GROQ_QWEN_MODEL` override).
10. **Prompt drift & invalid enum in few-shot prompt:** Root `configs/prompts/multimodal_few_shot.md:10` contains `"issue_type": "broken_screen"` (invalid — not in `contract.toml` allowed values). `code/configs/prompts/multimodal_system.md` and `multimodal_review.md` are stale copies missing prompt-injection defense and consistency rules.
11. **Unused `max_images_per_row` contract setting:** `claim_review_config.py` parses `config.vision.max_images_per_row` (default 6), but `claim_review_pipeline.py` never enforces it.
12. **Unused verification stage:** `multimodal_verify.md` is hashed into `manifest.json` but no deterministic verification stage runs or records its outcome.
13. **No offline-first vision provider:** Without live API keys, `LocalConservativeVisionProvider` returns empty/error-like output rather than a structured offline deterministic review, and `row_delay_seconds` still sleeps between rows.
14. **Relative-path crash in `pipeline.py:183,191,211`:** `contract_file.relative_to(root)` raises `ValueError` for contracts stored outside `project_root()`.
15. **No structured observability / audit trail:** No `trace_id`, per-stage `latency_ms`, structured JSON log lines, or append-only `audit_trail.jsonl`.
16. **`.gitignore` gaps:** Missing `.DS_Store`/temp patterns check (already has `.env`, `venv/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.orchestrate_image_cache/`; confirm `*.tmp`, `*.bak`).

---

## 4. Dependency-Ordered Execution Checklist

- [x] **1. Foundations & Editable Install:** Fix `pyproject.toml` / reinstall `pip install -e . --no-build-isolation --no-deps`, update `code/requirements.txt` (add `groq`), update `.env.example` & `code/.env.example`, tighten `.gitignore`, and add atomic write helpers in `artifacts.py`.
- [x] **2. Observability & Audit Trail:** Create `src/claim_orchestrator/observability.py` with `AuditEntry`, append-only `AuditTrail` (`audit_trail.jsonl`), and secret-redacted `StructuredLogger` (JSON lines with `trace_id`, `stage`, `latency_ms`, `provider`, `fallback_used`, `outcome`).
- [x] **3. Image & Path Security:** Harden `image_utils.py` with `validate_relative_image_path` / `resolve_safe_image_path` (block `../`, null bytes, out-of-root absolute paths), hard file-size limit (25 MB), and explicit `ImageValidationError`.
- [x] **4. Offline-First Provider Layer:** Upgrade `vision_failover.py` and `llm.py` with typed `ProviderTimeoutError` / `ProviderUpstreamError`, bounded retries on transient errors, explicit timeouts, deterministic `OfflineVisionProvider` (`offline` / `mock` / `ORCH_OFFLINE=true`), `GROQ_MODEL` / `GROQ_QWEN_MODEL` env support, and zero silent exceptions.
- [x] **5. Core Pipeline & Verification Gate:** Upgrade `claim_review_pipeline.py` with safe path resolution, `max_images_per_row` enforcement, atomic CSV checkpointing, logged resume-error handling, deterministic verification stage (`verify_claim_output`), `audit_trail.jsonl`, structured JSON logging, and zero row-delay in offline mode. Fix `relative_to(root)` in `pipeline.py`.
- [x] **6. Prompts, CLI & `code/` Sync:** Fix invalid `"broken_screen"` enum in `configs/prompts/multimodal_few_shot.md`, unify `configs/prompts/` and `code/configs/prompts/`, add `--offline` flag to `cli.py`, `code/main.py`, and `code/evaluation/main.py`, and sync `src/claim_orchestrator/` -> `code/src/claim_orchestrator/`.
- [x] **7. Exhaustive Offline Test Suite:** Fix the 2 existing failing tests and add comprehensive offline unit, end-to-end integration, failure-mode/adversarial (path traversal, malformed payloads, provider timeout/503, idempotent resume), and CLI tests.
- [x] **8. Offline Smoke Run & Verification:** Execute real end-to-end offline smoke run on sample data, save verified output to `docs/sample_smoke_output.json`.
- [x] **9. MNC Deployment & Docs Assets:** Add `Dockerfile`, `.github/workflows/ci.yml`, `docs/adr/001-completion-and-architecture-decisions.md`, and update `README.md`.
- [x] **10. Final Verification Gate & GitHub Push:** Run full test suite (0 failures, 0 errors, 0 skips), `python3 -m compileall .`, verify clean `git status` (no secrets/env/junk), commit, and push to GitHub.
