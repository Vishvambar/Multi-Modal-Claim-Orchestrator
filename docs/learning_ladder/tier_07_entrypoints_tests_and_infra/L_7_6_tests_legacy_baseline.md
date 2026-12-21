# Level 7.6 — Legacy Baseline Tests: Retrieval, LLM Setup & Demo Pipeline

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 7.6 — Legacy Baseline Tests: Retrieval, LLM Setup & Demo Pipeline`
- **Strict Prerequisites:** `Level 6.8`, `Level 6.11`
- **Exact Source Scope:**
  - `tests/test_retrieval.py` (Lines 1–33 — 2 tests)
  - `tests/test_llm_provider_setup.py` (Lines 1–45 — 3 tests)
  - `tests/test_demo_pipeline.py` (Lines 1–38 — 1 test)
- **Mastery Outcomes:**
  1. Explain how these 6 tests keep the preserved text-retrieval demo (`examples/demo_challenge/`) regression-free.
  2. Verify `test_demo_pipeline_matches_expected_output` asserts both exact CSV equality AND `overall_normalized_accuracy == 1.0`.

---

## Section 2: Plain-English Mental Model & Business "Why"
Even though the multimodal pipeline is the flagship, the legacy text-retrieval baseline still powers `hko demo`, `hko inspect`, and CI smoke verification. These 6 tests act as the **golden regression anchor** proving edits to shared utilities (`utils.py`, `artifacts.py`, `contracts.py`) never break the baseline.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
- **Golden-File Testing:** Comparing pipeline output row-for-row against committed `examples/demo_challenge/expected/output.csv` catches even subtle punctuation or ranking regressions immediately.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- Zero network calls; `test_demo_pipeline.py` writes a real demo run directory under `artifacts/runs/` (git-ignored).

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **`test_retrieval.py`:** `"charged twice"` hits `billing_refunds.md` first; `"forgot my password"` hits `account_access.md` first.
- **`test_llm_provider_setup.py`:** Generic `compat` provider construction, `auto` fallback candidate detection (`CEREBRAS_API_KEY`), and `compat` failing with `ProviderError` when `BASE_URL`/`MODEL` are missing.
- **`test_demo_pipeline.py`:** Runs `run_contract("examples/demo_challenge/contract.toml", provider_name="rule-based")`, asserts `expected_rows == predicted_rows` and `report["overall_normalized_accuracy"] == 1.0`.

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `test_demo_pipeline` executes full BM25 + rule escalation + artifact write + `evaluate_csv` → 100% golden match.
- **Trace B (Config Error):** `make_provider("compat", None)` with only `OPENAI_COMPAT_API_KEY` → raises `ProviderError`.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Runs in `<0.03s`, zero network, leaves one tiny git-ignored demo run under `artifacts/runs/`.

---

## Section 8: Rule, Math, or Prompt Anatomy
- Golden assertion: `self.assertEqual(expected_rows, predicted_rows)` checks exact string equality on every cell including escalation text.

---

## Section 9: Dependency & Call-Graph Map
- Tests `retrieval` (`6.3`), `llm` (`6.7`–`6.8`), `pipeline` (`6.10`–`6.11`), and `evaluation` (`6.9`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Golden-file testing is super strict and instant, though intentional copy changes require updating `expected/output.csv`.
- **Brutally Honest Code Audit:** `test_demo_pipeline.py` does not delete the generated `artifacts/runs/<timestamp>-demo-support-triage/` dir after running (harmless since git-ignored, minor disk accumulation over time).
- **3 MNC Interview Questions:**
  1. *Testing:* **Why keep golden tests for the legacy demo when building the multimodal pipeline?** → Both share `utils.py`, `artifacts.py`, `contracts.py`, `prompts.py`, and `retrieval.py`; golden tests catch regressions in shared primitives immediately.
  2. *Debugging:* **What does `test_compat_requires_base_url_and_model` guarantee?** → Partial provider env configuration fails loudly instead of silently skipping.
  3. *Quality:* **Why assert both `expected_rows == predicted_rows` AND `overall_normalized_accuracy == 1.0`?** → Verifies both exact row output AND that `evaluation.json` itself was emitted accurately.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_retrieval.py tests/test_llm_provider_setup.py tests/test_demo_pipeline.py -v`.
- **Rebuild-From-Scratch Target:** Add a test checking `test_retrieval.py` hits `shipping_delays.md` for `"my parcel has not moved"`.
- **Suggested Bonus Test:** Clean up `run_dir` inside `test_demo_pipeline.py` `finally:`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Which corpus doc ranks #1 for `"I was charged twice for my monthly plan"`?
   <details><summary>Reveal Answer</summary>`examples/demo_challenge/corpus/billing_refunds.md`.</details>
2. What exception does `make_provider("compat", None)` raise when `OPENAI_COMPAT_BASE_URL` is missing?
   <details><summary>Reveal Answer</summary>`ProviderError`.</details>
3. What is the exact `overall_normalized_accuracy` asserted by `test_demo_pipeline.py`?
   <details><summary>Reveal Answer</summary>`1.0`.</details>
4. Pitch this test group in 30 seconds.
   <details><summary>Reveal Answer</summary>Six fast offline regression tests lock down BM25 retrieval ranking, OpenAI-compatible provider setup validation, and 100% golden-file match for the legacy support-triage demo.</details>

