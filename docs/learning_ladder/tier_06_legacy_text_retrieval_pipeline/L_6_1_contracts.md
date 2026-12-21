# Level 6.1 — `contracts.py`: Legacy Text-Challenge Contracts & Shared Dataclasses

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.1 — contracts.py: Legacy Text-Challenge Contracts & Shared Dataclasses`
- **Strict Prerequisites:** `Level 1.2` (`utils.py`: `resolve_path`)
- **Exact Source Scope:** `src/claim_orchestrator/contracts.py` (Lines 1–147 — entire file)
  - Shared dataclasses also used by multimodal pipeline: `OutputField` (11–16), `RunSummary` (97–104)
  - Legacy dataclasses: `PromptPaths`, `RetrievalSettings`, `RuleSettings`, `ChallengeContract`, `Chunk`, `RetrievalHit`
  - Functions: `_validate_contract`, `load_contract`
- **Mastery Outcomes:**
  1. Explain which dataclasses (`OutputField`, `RunSummary`) are shared across both the legacy and multimodal pipelines.
  2. Trace how `_validate_contract` guarantees `id_column` is always present at index 0 of `passthrough_columns`.
  3. Compare `ChallengeContract.output_header()` with `ClaimReviewConfig.output_header()`.

---

## Section 2: Plain-English Mental Model & Business "Why"
`contracts.py` is the **shipping manifest template** for the original text-retrieval support-triage pipeline (`examples/demo_challenge/`). It declares the corpus directory, input/output CSVs, BM25 chunking settings, escalation keywords, and output columns in a single TOML file.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Shared Value Objects (`OutputField`, `RunSummary`):** Keeping tiny neutral dataclasses in `contracts.py` lets both pipelines reuse the exact same return summary and field-definition types without circular imports.
2. **Idempotent Header Assembly:** `ChallengeContract.output_header()` starts with `passthrough_columns` and appends any `output_fields` not already listed — avoiding duplicate columns when a field is both passthrough and declared.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** TOML path `str | Path`, optional `base: Path | None`.
- **Outputs:** Validated `ChallengeContract` instance.
- **Business Invariants Enforced Here:**
  - Case-insensitive unique column names across `output_header()` (`_validate_contract`, lines 107–113).
  - `id_column` always present in `passthrough_columns` (inserted at index 0 if absent, lines 114–115).
  - At least 1 `text_column` and 1 `output_field` required.
- **Side Effects:** Read-only TOML read.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 11–40:** `OutputField`, `PromptPaths`, `RetrievalSettings` (`top_k=5`, `min_score=0.0`, `max_chunks=8`, `chunk_size=900`, `chunk_overlap=120`), `RuleSettings` (`escalation_keywords`, `min_evidence_score`).
- **Lines 42–75:** `ChallengeContract` with `output_header()`, `to_dict()`, `field_names()`, `find_field(name)`.
- **Lines 78–104:** `Chunk`, `RetrievalHit`, `RunSummary`.
- **Lines 107–147:** `_validate_contract` and `load_contract` (using stdlib `tomllib`).

| Line(s) | Condition | Trigger Input | Exact Action |
| --- | --- | --- | --- |
| `59–61` | `field.name not in header` | Field not in passthrough | Appends to `header` |
| `111–112` | `lowered in seen` | Duplicate `"status"` & `"STATUS"` | Raises `ValueError` |
| `114–115` | `id_column not in passthrough_columns` | Omitted ID col | Inserts at index `0` |
| `116–119` | Empty `text_columns` or `output_fields` | Incomplete TOML | Raises `ValueError` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `examples/demo_challenge/contract.toml` → `tomllib.loads` → validates 0 duplicates, `id_column` at index 0 → returns `ChallengeContract`.
- **Trace B (Failure Path):** Empty `text_columns = []` → line 117 raises `ValueError("Contract must declare at least one text column.")`.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Pure read + validation, sub-millisecond, zero writes, safe `tomllib` data-only parsing.

---

## Section 8: Rule, Math, or Prompt Anatomy
- Default chunking: `chunk_size=900`, `chunk_overlap=120` (~13% overlap preserves sentences across boundaries).

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `utils.resolve_path` (`1.2`).
- **Forward Pointer:** Shared by `claim_review_config.py` (`1.5`), `claim_review_pipeline.py` (`5.5`), and all Tier 6 modules (`6.2`–`6.11`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Shared `contracts.py` keeps the repo compact; *rejected* splitting into separate `schemas/` package.
- **Brutally Honest Code Audit:**
  1. `contracts.py:115`: `_validate_contract` mutates `contract.passthrough_columns` in place (`insert(0, ...)`) while validating.
  2. `contracts.py:124-146`: Missing `name`, `corpus_dir`, `input_csv`, or `id_column` raises raw `KeyError`.
- **3 MNC Interview Questions:**
  1. *Architecture:* **Why is `RunSummary` identical for both pipelines?** → Uniform CLI contract: `cli.py` prints `stable_json(asdict(summary))` regardless of which pipeline ran.
  2. *Debugging:* **What happens if `id_column` is listed in `output_fields` with different casing than `passthrough_columns`?** → `_validate_contract` detects the case-insensitive duplicate and raises `ValueError`.
  3. *Design:* **Why `slots=True` on all contract dataclasses?** → Lower memory footprint and strict attribute names preventing silent typo bugs.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Pass a TOML with `text_columns = []` to `load_contract` and confirm `ValueError`.
- **Rebuild-From-Scratch Target:** Rewrite `_validate_contract` without mutating `contract.passthrough_columns`.
- **Suggested Bonus Test:** Verify `load_contract` inserts `id_column` at index `0` when omitted from `passthrough_columns`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Which two dataclasses in `contracts.py` are reused by the multimodal pipeline?
   <details><summary>Reveal Answer</summary>`OutputField` and `RunSummary`.</details>
2. What does `ChallengeContract.output_header()` guarantee about duplicates?
   <details><summary>Reveal Answer</summary>It skips any `output_field` already present in `passthrough_columns`, and `_validate_contract` rejects case-insensitive duplicates.</details>
3. What default `chunk_size` and `chunk_overlap` does `RetrievalSettings` use?
   <details><summary>Reveal Answer</summary>`chunk_size=900`, `chunk_overlap=120`.</details>
4. Pitch `contracts.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`contracts.py` defines the typed slotted schema objects shared across the repo (`OutputField`, `RunSummary`) plus the TOML loader and validator for the legacy text-retrieval pipeline (`ChallengeContract`, `Chunk`, `RetrievalHit`).</details>

