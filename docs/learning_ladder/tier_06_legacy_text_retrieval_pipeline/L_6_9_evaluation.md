# Level 6.9 — `evaluation.py`: Legacy ID-Joined CSV Evaluator

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.9 — evaluation.py: Legacy ID-Joined CSV Evaluator`
- **Strict Prerequisites:** `Level 1.2` (`utils.py`: `collapse_whitespace`)
- **Exact Source Scope:** `src/claim_orchestrator/evaluation.py` (Lines 1–72 — entire file)
  - Functions: `_normalize`, `_read_rows`, `evaluate_csv`
- **Mastery Outcomes:**
  1. Contrast `evaluation.py` (dict-joined by `id_column`) with `multimodal_evaluation.py` (position-joined + set-aware).
  2. Explain why `missing_ids` and `extra_ids` catch dropped or phantom predictions cleanly.

---

## Section 2: Plain-English Mental Model & Business "Why"
For single-ticket text benchmarks where every row has a unique `ticket_id`, joining predictions to ground truth by **ID** (rather than row position) ensures one missing ticket doesn't ruin scoring for every row below it.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
- **Set Difference for Coverage Auditing:** `missing_ids = sorted(set(expected) - set(predicted))` and `extra_ids = sorted(set(predicted) - set(expected))`.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `expected_path`, `predicted_path`, keyword-only `id_column`.
- **Outputs:** Dict with `compared_rows`, `missing_ids`, `extra_ids`, `exact_matches`, `normalized_matches`, `normalized_accuracy`, `overall_normalized_accuracy`.
- **Side Effects:** Read-only CSV reads.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 9–18:** `_normalize` (joins list if present, collapses whitespace, lowercases) and `_read_rows` (indexes rows by `row[id_column]`).
- **Lines 21–72 (`evaluate_csv`):** Excludes `id_column` from scored `fields`, tracks `missing_ids`/`extra_ids`, scores exact & normalized matches on overlapping IDs, guards division by zero with `max(compared_rows, 1)`.

| Line(s) | Condition | Trigger | Exact Action |
| --- | --- | --- | --- |
| `10–11` | `isinstance(value, list)` | List value | Joins with spaces |
| `44–45` | `predicted is None` | Missing ID in predicted CSV | Skips row (already tracked in `missing_ids`) |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** Demo expected vs predicted (all IDs match, same text) → `overall_normalized_accuracy = 1.0`, `missing_ids = []`, `extra_ids = []`.
- **Trace B (Dropped Row):** Row `"T2"` missing from predicted → `missing_ids = ["T2"]`, remaining rows still scored accurately!

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Read-only, O(R × C), sub-millisecond. Duplicate `id_column` values silently overwrite earlier entries in the dict comprehension (line 18).

---

## Section 8: Rule, Math, or Prompt Anatomy
- `overall_normalized_accuracy = sum(normalized_matches.values()) / max(len(fields) * max(compared_rows, 1), 1)`.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `utils.collapse_whitespace` (`1.2`).
- **Forward Pointer:** `pipeline.py` (`6.11`), `cli.py evaluate` (`7.1`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** ID-join excels when IDs are unique (`ticket_id`), whereas `multimodal_evaluation.py` uses positional join because one `user_id` could appear multiple times in `claims.csv`.
- **Brutally Honest Code Audit:** `evaluation.py:18` silently keeps the *last* row if `id_column` contains duplicates.
- **3 MNC Interview Questions:**
  1. *Evaluation:* **Why exclude `id_column` from `fields`?** → Scoring an ID you joined on would artificially inflate accuracy with guaranteed 100% matches.
  2. *Comparison:* **Why does `evaluation.py` join by ID while `multimodal_evaluation.py` compares positionally?** → Legacy tickets have unique IDs; multimodal claims are keyed by `user_id` + `image_paths` + `user_claim` + `claim_object`.
  3. *Edge Case:* **What happens if `expected.csv` has 0 rows?** → `fields = []`, `compared_rows = 0`, `overall_normalized_accuracy = 0.0` (no crash).

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m claim_orchestrator evaluate --expected examples/demo_challenge/expected/output.csv --predicted examples/demo_challenge/expected/output.csv --id-column ticket_id`.
- **Rebuild-From-Scratch Target:** Rewrite `evaluate_csv()` raising `ValueError` on duplicate IDs.
- **Suggested Bonus Test:** Verify `missing_ids` and `extra_ids` when IDs partially overlap.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why does `evaluation.py` skip `id_column` when building `fields`?
   <details><summary>Reveal Answer</summary>It is the join key, so it would always trivially match and distort accuracy.</details>
2. What two coverage lists catch dropped or hallucinated ticket IDs?
   <details><summary>Reveal Answer</summary>`missing_ids` and `extra_ids` (lines 38–39).</details>
3. What happens on duplicate `id_column` keys in `_read_rows`?
   <details><summary>Reveal Answer</summary>The dict comprehension silently overwrites earlier rows with the last occurrence.</details>
4. Pitch `evaluation.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`evaluation.py` joins expected and predicted CSVs by `id_column`, reports `missing_ids`/`extra_ids`, excludes the join key, and computes exact + whitespace/case-normalized accuracy.</details>

