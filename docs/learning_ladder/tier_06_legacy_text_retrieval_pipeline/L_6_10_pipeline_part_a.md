# Level 6.10 — `pipeline.py` (Part A): Legacy Pipeline Setup & Row Processing Loop

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.10 — pipeline.py (Part A): Legacy Pipeline Setup & Row Processing Loop`
- **Strict Prerequisites:** `Level 1.3`, `Level 6.2`–`6.9`
- **Exact Source Scope:** `src/claim_orchestrator/pipeline.py` (Lines 1–165)
  - Helpers: `_read_input_rows`, `_write_output_csv`, `build_query`, `_display_path`, `_first_allowed_values`
  - First half of `run_contract(...)`: index build, provider creation, per-row search, escalation gate, provider dispatch, `finalize_values`
- **Mastery Outcomes:**
  1. Trace how `run_contract` skips calling the LLM completely when `escalation_reasons` is non-empty!
  2. Explain why `ProviderError` converts cleanly into an escalation reason instead of crashing the batch.

---

## Section 2: Plain-English Mental Model & Business "Why"
Part A of `pipeline.py` is the **assembly line for support tickets**: load docs → build BM25 index → for each ticket, search → classify → check escalation gates → call LLM only if safe → finalize deterministic output.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
- **Short-Circuit LLM Guard:** `draft = {} if escalation_reasons else provider.generate(...)` saves API cost and blocks hallucinated answers on risky/low-evidence tickets.
- **Safe Relative Path Helper (`_display_path`):** Prevents `ValueError` crashes when a contract sits outside `project_root()`.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- Reads CSV + corpus, queries `LexicalIndex`, builds `output_rows`, `retrieval_rows`, and `transcript_rows` in memory (written in Part B).

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 37–71:** CSV helpers, `build_query` (joins non-empty `text_columns` with `"\n"`), `_display_path`, `_first_allowed_values`.
- **Lines 74–165 (`run_contract` loop):** Loads env/contract/chunks, builds `LexicalIndex`, makes `provider`, reads `input_rows[:max_rows]`, runs `index.search`, `infer_product_area`, `classify_request_type`, `find_escalation_reasons`, conditional `provider.generate`, `finalize_values`, appends output/retrieval/transcript rows.

| Line(s) | Condition / Exception | Trigger | Exact Action |
| --- | --- | --- | --- |
| `92–93` | `max_rows is not None` | Smoke run | Slices `input_rows[:max_rows]` |
| `116–120` | `if escalation_reasons` | Risky/low-score ticket | Skips `provider.generate`; sets `draft = {}` |
| `121–123` | `except ProviderError` | LLM API down | Moves error into `escalation_reasons`; `draft = {}` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** Billing duplicate-charge ticket → strong BM25 hit → no escalation → `RuleBasedProvider` drafts reply → `finalize_values` emits `status="replied"`.
- **Trace B (Provider Failure Path):** Live provider raises `ProviderError` → caught at line 121 → row escalates safely instead of crashing batch.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Note:** Unlike `claim_review_pipeline.py`, legacy `pipeline.py` buffers all `output_rows` in memory and writes once at the end (Part B).

---

## Section 8: Rule, Math, or Prompt Anatomy
- `top_k = min(contract.retrieval.top_k, contract.retrieval.max_chunks)` ensures retrieved chunks never exceed the configured prompt cap.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `artifacts`, `contracts`, `corpus`, `evaluation`, `llm`, `retrieval`, `rules`, `utils`.
- **Forward Pointer:** Part B (`6.11`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Write-once-at-end is simple for small fast demo CSVs; multimodal pipeline upgraded to per-row atomic checkpointing for slow free-tier APIs.
- **Brutally Honest Code Audit:** `pipeline.py:42-49` uses direct `DictWriter` instead of `artifacts.write_csv_atomic`.
- **3 MNC Interview Questions:**
  1. *Cost/Safety:* **Why skip `provider.generate` when `escalation_reasons` is non-empty?** → Eliminates token spend and hallucination risk on tickets already destined for human escalation.
  2. *Resilience:* **What happens if the LLM fails on row 3 of 10?** → Row 3 escalates cleanly with the error reason, and rows 4–10 still complete.
  3. *Architecture:* **Why does `pipeline.py` have `max_chunks` in addition to `top_k`?** → Hard safety ceiling capping prompt size even if a contract raises `top_k`.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m claim_orchestrator demo` and inspect the generated `retrieved_evidence.jsonl`.
- **Rebuild-From-Scratch Target:** Switch `_write_output_csv` to reuse `artifacts.write_csv_atomic`.
- **Suggested Bonus Test:** Inject a failing fake provider and assert `run_contract` escalates the row cleanly without raising.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. What does `build_query` use to join multiple `text_columns`?
   <details><summary>Reveal Answer</summary>`"\n"` (newline, skipping blank columns).</details>
2. What happens when `provider.generate` raises `ProviderError`?
   <details><summary>Reveal Answer</summary>It is caught on line 121, converted to `escalation_reasons = [str(exc)]`, and `draft = {}`.</details>
3. How is `top_k` capped in `run_contract`?
   <details><summary>Reveal Answer</summary>`min(contract.retrieval.top_k, contract.retrieval.max_chunks)` (line 108).</details>
4. Pitch `pipeline.py` Part A in 30 seconds.
   <details><summary>Reveal Answer</summary>Part A indexes the corpus via BM25, iterates input rows, short-circuits LLM calls on escalated tickets, catches `ProviderError` safely, and finalizes deterministic contract-compliant outputs.</details>

