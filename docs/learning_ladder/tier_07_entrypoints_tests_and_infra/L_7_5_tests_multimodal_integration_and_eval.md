# Level 7.5 — Integration & Evaluation Tests: Multimodal End-to-End Flow

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 7.5 — Integration & Evaluation Tests: Multimodal End-to-End Flow`
- **Strict Prerequisites:** `Level 5.5`, `Level 5.6`, `Level 7.1`
- **Exact Source Scope:**
  - `tests/test_claim_review_integration.py` (Lines 1–328 — 3 tests)
  - `tests/test_multimodal_evaluation.py` (Lines 1–59 — 1 test)
- **Mastery Outcomes:**
  1. Trace all 4 scenarios exercised in `test_end_to_end_happy_contra_traversal_timeout_and_resume` plus idempotent re-run verification.
  2. Explain how `test_verify_claim_output_catches_invalid_ids_and_enums` verifies defense-in-depth directly.

---

## Section 2: Plain-English Mental Model & Business "Why"
If unit tests check each Lego brick, `test_claim_review_integration.py` drops the **entire assembled car** onto a test track: happy claim, contradicted claim, path-traversal attack (`../../etc/passwd`), upstream timeout, audit trail inspection, AND idempotent resume on re-run!

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
- **Self-Contained Temp Workspace (`_write_test_workspace`):** Builds synthetic CSVs, valid JPEG magic bytes, and a patched contract inside `TemporaryDirectory()`, deleting `run_dir` in `finally:` so the repo stays spotless.
- **Subprocess CLI Smoke Test:** Runs `[sys.executable, "-m", "claim_orchestrator", "run-claims", "--help"]` asserting `--offline` and `--structured-logs` are exposed.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- Creates temporary run dir under `artifacts/runs/` and deletes it cleanly in `finally:`.
- Zero external API calls.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **`test_claim_review_integration.py`:**
  - `_FakeRouter` (lines 25–76): injectable router returning scripted dicts or raising exceptions, tracking `calls` and `last_attempts`.
  - `_write_test_workspace` (lines 79–210): writes 4 claims (`u_happy`, `u_contra`, `u_traversal`, `u_timeout`), history, requirement, and contract.
  - `test_end_to_end_happy_contra_traversal_timeout_and_resume`: asserts `supported`, `contradicted`, blocked traversal (`NEI`, `valid_image=false`, `manual_review_required`, router NOT called!), timeout fallback (`router.calls == 3`), `audit_trail.jsonl` has `>= 12` entries with `blocked_paths` and `provider_failover_exhausted`, then re-runs confirming `router.calls` stays `3` (idempotent resume!).
  - `test_verify_claim_output_catches_invalid_ids_and_enums`: injects `hallucinated_id`, `broken_screen`, `severity="high"` on `NEI`, and `blocked_paths=["../evil.jpg"]`.
  - `test_cli_offline_smoke_help`: subprocess check of `--offline` & `--structured-logs`.
- **`test_multimodal_evaluation.py`:** Verifies order-independent comparison of `risk_flags` and `supporting_image_ids` achieves `overall_normalized_accuracy == 1.0`.

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Full 4-Row Run):** `u_happy`→`supported`, `u_contra`→`contradicted`, `u_traversal`→blocked before router, `u_timeout`→`failover_error` fallback. Total `router.calls = 3`.
- **Trace B (Idempotent Re-Run):** Second `run_claim_review(...)` loads all 4 verified rows from `output.csv` → `router.calls` remains `3`.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Runs in `~0.15s`; `finally: shutil.rmtree(run_dir, ignore_errors=True)` guarantees clean workspace even on assertion failure.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `audit_trail.jsonl` produces `>= 12` entries across 4 rows (intake + extract + review + verify per row ≈ 16 entries).

---

## Section 9: Dependency & Call-Graph Map
- Exercises `claim_review_config` (`1.5`), `claim_review_pipeline` (`5.5`), `multimodal_evaluation` (`5.6`), and `cli` (`7.1`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Using `_FakeRouter` makes integration tests deterministic and instant while exercising 100% of real orchestration code.
- **Brutally Honest Code Audit:** Running `test_end_to_end` calls `_update_evaluation_report`, which temporarily updates `evaluation/evaluation_report.md` in the repo root! (Worth passing a flag to skip overwriting repo-level report during tests.)
- **3 MNC Interview Questions:**
  1. *Testing:* **How do you prove `u_traversal` never touched the vision router?** → Assert `router.calls == 3` across 4 input rows and check `audit_trail.jsonl` has `stage="intake_validate", outcome="blocked_paths"`.
  2. *Idempotency:* **How does the test prove resume is idempotent?** → Captures `calls_before = router.calls`, re-runs `run_claim_review`, and asserts `router.calls == calls_before`.
  3. *Debugging:* **What subtle side effect does running `test_claim_review_integration.py` have?** → `_update_evaluation_report` overwrites `<root>/evaluation/evaluation_report.md` with the 4-row synthetic stats.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_claim_review_integration.py tests/test_multimodal_evaluation.py -v`.
- **Rebuild-From-Scratch Target:** Add a 5th row testing `max_images_per_row=6` truncation against 8 synthetic images.
- **Suggested Bonus Test:** Assert `evaluation/evaluation_report.md` is not mutated by test runs once a `report_path` parameter is added.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why is `router.calls == 3` instead of `4` in `test_end_to_end_happy_contra_traversal_timeout_and_resume`?
   <details><summary>Reveal Answer</summary>Row 3 (`u_traversal`: `../../etc/passwd`) is blocked during `intake_validate`, so `image_paths` is empty and the router is never invoked.</details>
2. What does `test_verify_claim_output_catches_invalid_ids_and_enums` verify about `"img_1;hallucinated_id"`?
   <details><summary>Reveal Answer</summary>It strips `hallucinated_id` and keeps only `"img_1"`.</details>
3. What does `test_set_columns_are_compared_order_independently` prove?
   <details><summary>Reveal Answer</summary>Reversed semicolon order in `risk_flags` and `supporting_image_ids` still scores `overall_normalized_accuracy == 1.0`.</details>
4. Pitch this test group in 30 seconds.
   <details><summary>Reveal Answer</summary>Four integration/evaluation tests verify the full multimodal lifecycle end-to-end with an injected fake router (happy, contradicted, path traversal, timeout, audit trail, idempotent resume), the verify gate, CLI `--offline` flags, and order-independent set scoring.</details>

