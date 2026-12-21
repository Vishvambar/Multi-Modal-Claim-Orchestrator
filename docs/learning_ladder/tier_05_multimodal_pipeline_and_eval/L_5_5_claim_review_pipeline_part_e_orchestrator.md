# Level 5.5 — Claim Review Pipeline (Part E): `run_claim_review` Orchestrator

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 5.5 — Claim Review Pipeline (Part E): run_claim_review Orchestrator`
- **Strict Prerequisites:** `Level 4.3` (`vision_failover.py`), `Level 5.1`–`5.4`
- **Exact Source Scope:** `src/claim_orchestrator/claim_review_pipeline.py` (Lines 731–1155 — `run_claim_review`)
- **Mastery Outcomes:**
  1. Trace all 5 audited stages per claim row (`intake_validate`, `extract_context`, `vision_review`, `verify_gate`, `checkpoint_persist`).
  2. Explain why `expected_path.resolve() == input_path.resolve()` guards sample evaluation.
  3. Trace how `offline`, injectable `router`, `max_images_per_row`, atomic mirroring, and manifest generation work together.

---

## Section 2: Plain-English Mental Model & Business "Why"
`run_claim_review` is the **assembly-line supervisor** tying together every single brick from Tiers 1–4 and Parts A–D:
1. Loads `.env`, contract, input CSV, `user_history.csv`, `evidence_requirements.csv`, and router (`OfflineVisionProvider` or `SequentialVisionRouter`).
2. Creates a timestamped run dir + `audit_trail.jsonl` + `StructuredLogger`, then resumes any verified prefix from `output.csv`.
3. For each remaining row, mints a fresh `trace_id` and executes: **intake → context extraction → vision review → verify gate → atomic checkpoint + mirror**.
4. Writes `manifest.json` (contract hash + prompt hashes + stats), `claim_reviews.jsonl`, `run_transcript.md`, `resolved_contract.toml`, optional `evaluation.json`, and updates `evaluation_report.md`.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Dependency Injection for Testability (`router: Any | None = None`):** Passing a fake router into `run_claim_review` lets integration tests deterministically simulate happy paths, contradictions, timeouts, and failovers in `<0.2s` with zero mocking globals!
2. **Atomic Mirroring:** Copies `run_dir/output.csv` to a `.tmp` sibling next to `config.output_csv` and swaps via `os.replace(tmp_mirror, mirrored_output)`.
3. **Evaluation Guard (`expected_path.resolve() == input_path.resolve()`):** Prevents accidentally scoring unlabeled production `claims.csv` predictions against `sample_claims.csv` labels!

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `contract_path`, optional `max_rows`, `offline: bool | None`, `router`, `structured_logs: bool`.
- **Outputs:** `RunSummary(run_dir, output_csv, rows_processed, provider, model, evaluation_path)`.
- **Side Effects / Disk Writes:** Creates `artifacts/runs/<stamp>-<slug>/` containing `output.csv`, `audit_trail.jsonl`, `manifest.json`, `claim_reviews.jsonl`, `run_transcript.md`, `resolved_contract.toml`, optional `evaluation.json`; atomically mirrors `config.output_csv`; updates `evaluation/evaluation_report.md`.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

- **Lines 731–798 (Startup & Resume):** Loads `.env`, contract, CSVs; computes `is_offline_mode`; builds `active_router` (or uses injected `router`); creates `run_dir`, `audit_trail`, `logger`; loads verified resume prefix and mirrors if non-empty.
- **Lines 800–821 (Stats & Delay):** Initializes `stats` dict (tracking calls, attempts, providers, tokens, missing images, `blocked_image_paths_total`, `verify_violations_total`). Forces `row_delay_seconds = 0.0` in offline mode!
- **Lines 823–864 (Stage 1 — `intake_validate`):** Generates `trace_id`, resolves safe image paths, enforces `max_images = max(1, int(config.vision.max_images_per_row))`, truncates excess images, updates `blocked_image_paths_total`, logs audit entry.
- **Lines 866–893 (Stage 2 — `extract_context`):** Joins `user_history`, derives `history_flags`, parses issue/part guesses, filters top-5 requirements, logs audit entry.
- **Lines 895–1000 (Stage 3 — `vision_review`):**
  - If `not image_paths`: emits `_claim_review_fallback` (`provider="none"`, distinct reason for `blocked_paths` vs missing).
  - Else: builds prompt, calls `active_router.review(prompt_text, image_paths)`, updates stats, normalizes via `_normalize_claim_review_output`, logs audit entry.
  - On `VisionProviderError`: emits `_claim_review_fallback` (`provider="failover_error"`), counts failed attempts, logs `provider_failover_exhausted`.
- **Lines 1002–1018 (Stage 4 — `verify_gate`):** Calls `verify_claim_output(...)`, increments `verify_violations_total`, logs `"adjusted"` or `"passed"`.
- **Lines 1020–1077 (Stage 5 — `checkpoint_persist` & Sleep):** Appends row, writes atomic CSV + atomic mirror, emits `StructuredLogger` event, prints progress line, records `review_rows` & `transcript_rows`, sleeps `row_delay_seconds` if live & not last row.
- **Lines 1079–1155 (Final Artifacts & Return):** Final CSV/mirror write, SHA-256 prompt hashes, `manifest.json`, `claim_reviews.jsonl`, `run_transcript.md`, `resolved_contract.toml`, conditional `evaluation.json`, `_update_evaluation_report`, returns `RunSummary`.

### Branch & Exception Matrix
| Line(s) | Condition / Exception | Trigger Input | Exact Action |
| --- | --- | --- | --- |
| `754–758` | `offline is not None` vs `ORCH_OFFLINE` | `--offline` CLI flag | Overrides env var |
| `816–820` | `is_offline_mode` | Offline run | Forces `row_delay_seconds = 0.0` |
| `834–837` | `len(image_paths) > max_images` | Row with 9 images (cap 6) | Truncates to first 6, records rule in audit trail |
| `897–924` | `not image_paths` | Missing or traversal-only row | Skips router; conservative fallback |
| `966–1000` | `except VisionProviderError` | All providers failed | Fallback + `provider_failover_exhausted` audit |
| `1074–1075` | `row_delay_seconds > 0 and row_number < len` | Live non-final row | Sleeps throttle delay |
| `1124` | `expected_path.resolve() == input_path.resolve()` | Sample eval run | Writes `evaluation.json` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Offline Sample Row)
| Step | Stage | Provider / Rule | Audit Outcome | `output.csv` Row |
| --- | --- | --- | --- | --- |
| 1 | `intake_validate` | `valid=1 missing=0 blocked=0` | `"ok"` | — |
| 2 | `extract_context` | `issue_guess`, `part_guess`, `reqs=5` | `"ok"` | — |
| 3 | `vision_review` | `offline_deterministic` | `"not_enough_information"` | `fallback_used=True` |
| 4 | `verify_gate` | `contract_ok` | `"passed"` | Validated 14-col row |
| 5 | `checkpoint_persist` | `write_csv_atomic` + mirror | JSON log emitted | Row persisted atomically |

### Trace B — Adversarial Path (Traversal Row `../../etc/passwd`)
| Step | Stage | Event | Audit Outcome | `output.csv` Row |
| --- | --- | --- | --- | --- |
| 1 | `intake_validate` | `blocked=1, valid=0` | `"blocked_paths"` (`escalated=True`) | — |
| 2 | `vision_review` | Router skipped (`not image_paths`) | `"skipped_no_usable_images"` | `valid_image="false"`, `NEI` |
| 3 | `verify_gate` | `blocked_unsafe_paths:1` | `"adjusted"` | `manual_review_required` enforced |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Every completed row is already atomically checkpointed to `output.csv` and mirrored; `audit_trail.jsonl` is flushed per stage. Re-running resumes right at the next row.
- **Resource / Latency Profile:** Sequential execution (no concurrency fan-out). Live runtime ≈ `rows * (provider_latency + row_delay_seconds)`; offline ≈ ~0.4s/row.
- **Security & Privacy Surface:** Blocked paths never reach router or base64 encoding; secrets never enter manifest or audit trail.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `max_images = max(1, int(config.vision.max_images_per_row))`: Guarantees at least 1 image is kept even if misconfigured to `0`.
- `provider="offline" if is_offline_mode else "vision_failover"` in `RunSummary`.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `artifacts`, `claim_review_config`, `contracts.RunSummary`, `image_utils`, `multimodal_evaluation`, `multimodal_helpers`, `observability`, `prompts.read_prompt`, `utils`, `vision_failover`.
- **Forward Pointer Only:** Called by `cli.py` (`7.1`), `code/main.py`, `code/evaluation/main.py`, `code/evaluation/experiment_loop.py` (`7.2`), and `test_claim_review_integration.py` (`7.5`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Per-row atomic checkpointing vs write-once-at-end — slightly more disk I/O (~44 fsyncs), massive win in crash resilience on 20-minute free-tier runs.
- **Brutally Honest Code Audit:**
  1. `claim_review_pipeline.py:834-837`: Truncating `image_paths` to `max_images` does not simultaneously trim `image_ids`, so `image_ids` passed to `_build_review_prompt` and `verify_claim_output` can still include truncated IDs!
  2. `claim_review_pipeline.py:779-782`: The initial resume mirror uses `shutil.copyfile(output_path, mirrored_output)` directly (not temp+`os.replace`, unlike lines 1025–1028).
  3. `claim_review_pipeline.py:1100-1102`: `prompt_hashes["verify"]` hashes `multimodal_verify.md`, which is informative for versioning though not sent to an LLM.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why accept an optional `router` parameter on `run_claim_review`?** → Clean dependency injection lets integration tests exercise the entire pipeline, verify gate, audit trail, and resume logic deterministically with zero network calls.
  2. *Reliability:* **How does `run_claim_review` guarantee zero wasted API calls after an interruption?** → Per-row atomic checkpointing + identity-verified resume prefix skips all already completed rows.
  3. *Debugging:* **Why did the pipeline check `expected_path.resolve() == input_path.resolve()` before running evaluation?** → Prevents silently producing bogus accuracy scores by comparing unlabeled test `claims.csv` predictions against `sample_claims.csv` labels.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_claim_review_integration.py -k test_end_to_end -v` and verify all 4 scenarios (supported, contradicted, path traversal, timeout) + idempotent resume pass.
- **Rebuild-From-Scratch Target:** Trace and rewrite the `intake_validate` + `max_images_per_row` truncation block so `image_ids` stays synchronized with `image_paths`.
- **Suggested Bonus Test:** Add a test with 8 images and `max_images_per_row=6` asserting `audit_trail.jsonl` records `rule_triggered="max_images_per_row=6"`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. List all 5 audit-trail stage names emitted per row by `run_claim_review`.
   <details><summary>Reveal Answer</summary>`intake_validate`, `extract_context`, `vision_review`, `verify_gate`, and `checkpoint_persist` (logged via `StructuredLogger`).</details>
2. Why is `row_delay_seconds` forced to `0.0` in offline mode?
   <details><summary>Reveal Answer</summary>There are no external API rate limits to throttle in offline deterministic mode.</details>
3. When does `run_claim_review` write `evaluation.json`?
   <details><summary>Reveal Answer</summary>Only when `config.expected_csv` exists AND resolves to the exact same file as `config.input_csv` (line 1124).</details>
4. Pitch `run_claim_review` in 30 seconds.
   <details><summary>Reveal Answer</summary>`run_claim_review` is the end-to-end multimodal orchestrator: resume-safe intake, safe path gating, deterministic context enrichment, offline/live vision dispatch, normalization, pure-Python verification gate, atomic checkpointing, append-only `audit_trail.jsonl`, reproducible manifest hashing, and sample-only evaluation.</details>

