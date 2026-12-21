# Level 5.6 — `multimodal_evaluation.py`: Set-Aware 14-Column CSV Evaluator

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 5.6 — multimodal_evaluation.py: Set-Aware 14-Column CSV Evaluator`
- **Strict Prerequisites:** `Level 1.2` (`utils.py`: `collapse_whitespace`), `Level 5.5`
- **Exact Source Scope:** `src/claim_orchestrator/multimodal_evaluation.py` (Lines 1–104 — entire file)
  - Constants: `DEFAULT_SET_COLUMNS`, `DEFAULT_IDENTITY_COLUMNS`
  - Functions: `_read_rows`, `_normalize_scalar`, `_normalize_set_field`, `evaluate_claim_review_csv`
- **Mastery Outcomes:**
  1. Explain why `risk_flags` and `supporting_image_ids` must be evaluated order-independently as sets.
  2. Trace how `row_identity_mismatches` catches misaligned row order between `expected.csv` and `predicted.csv`.
  3. Distinguish `exact_accuracy` from `normalized_accuracy` and `overall_normalized_accuracy`.

---

## Section 2: Plain-English Mental Model & Business "Why"
If ground truth says `supporting_image_ids = "img_2;img_1"` and your model says `"img_1;img_2"`, a naive string equality check scores **0% (wrong!)** even though the answer is 100% right. `multimodal_evaluation.py` is the **fair exam grader** that compares sets without caring about order, normalizes whitespace/casing on text fields, and flags shifted row alignment.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Canonical Set Comparison:** `_normalize_set_field` splits on `;`, lowercases, strips whitespace, drops `"none"`, deduplicates with `set()`, and returns a sorted `tuple[str, ...]`.
2. **Dual Metrics (Exact vs Normalized):** Exact measures strict byte-for-byte fidelity; Normalized measures semantic/set equivalence regardless of casing, extra spaces, or semicolon order.
3. **Zero-Division Guard:** `denominator = max(compared_rows, 1)` avoids `ZeroDivisionError` on empty CSVs.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `expected_path`, `predicted_path`, optional `set_columns`, optional `identity_columns`.
- **Outputs:** Report dict with `expected_rows`, `predicted_rows`, `compared_rows`, `row_count_match`, `row_identity_mismatches` (1-indexed row numbers), `set_columns`, `exact_matches`, `normalized_matches`, `exact_accuracy`, `normalized_accuracy`, `overall_normalized_accuracy`.
- **Side Effects:** Read-only CSV reads.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 9–28 (constants & normalizers)
DEFAULT_SET_COLUMNS = {"risk_flags", "supporting_image_ids"}
DEFAULT_IDENTITY_COLUMNS = ["user_id", "image_paths", "user_claim", "claim_object"]

def _normalize_scalar(value: object) -> str:
    return collapse_whitespace(str(value)).lower()

def _normalize_set_field(value: object) -> tuple[str, ...]:
    parts = [part.strip().lower() for part in str(value).split(";")
             if part.strip() and part.strip().lower() != "none"]
    return tuple(sorted(set(parts)))
```

```python
# Lines 31–104 (evaluate_claim_review_csv)
def evaluate_claim_review_csv(expected_path, predicted_path, *, set_columns=None, identity_columns=None):
    expected_rows = _read_rows(expected_path)
    predicted_rows = _read_rows(predicted_path)
    fields = list(expected_rows[0].keys()) if expected_rows else []
    compared_rows = min(len(expected_rows), len(predicted_rows))
    ...
    for index in range(compared_rows):
        expected, predicted = expected_rows[index], predicted_rows[index]
        if identity and any(expected.get(col, "") != predicted.get(col, "")
                            for col in identity if col in expected):
            row_identity_mismatches.append(index + 1)
        for field in fields:
            ev, pv = expected.get(field, ""), predicted.get(field, "")
            if ev == pv:
                exact_matches[field] += 1
            if field in set_columns_normalized:
                if _normalize_set_field(ev) == _normalize_set_field(pv):
                    normalized_matches[field] += 1
            elif _normalize_scalar(ev) == _normalize_scalar(pv):
                normalized_matches[field] += 1
    denominator = max(compared_rows, 1)
    return { ... "overall_normalized_accuracy": round(sum(normalized_matches.values()) / max(len(fields) * denominator, 1), 4) }
```

### Branch & Exception Matrix
| Line(s) | Condition | Trigger Input | Exact Action |
| --- | --- | --- | --- |
| `22–28` | Empty / `"none"` / duplicate items | `"b;a;a;none"` | Returns `("a", "b")` |
| `48` | `if expected_rows else []` | Empty expected CSV | Avoids `IndexError` |
| `58–62` | Any identity column mismatch | Row 2 swapped | Appends 1-indexed `index + 1` |
| `67–79` | Set column vs scalar column | `risk_flags` vs `claim_status` | Compares sorted tuple vs normalized string |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Reversed Semicolon Order)
| Step | Line(s) | Expression | Result | Why |
| --- | --- | --- | --- | --- |
| 1 | `67–68` | `"img_2;img_1" == "img_1;img_2"` | `False` (`exact_matches = 0`) | Order differs |
| 2 | `71–74` | `("img_1","img_2") == ("img_1","img_2")` | `True` (`normalized_matches = 1`) | Set equivalence! |

### Trace B — Failure Path (Row Count Mismatch & Identity Shift)
| Step | Line(s) | Expression | Result | Why |
| --- | --- | --- | --- | --- |
| 1 | `49` | `compared_rows = min(20, 5)` | `5` | Compares prefix only |
| 2 | `93` | `row_count_match` | `False` | Flags partial predictions |
| 3 | `58–62` | Swapped `user_id` at row 1 | `row_identity_mismatches = [1]` | Alerts misalignment |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Read-only.
- **Resource / Latency Profile:** O(R × C), sub-millisecond for 20–1000 rows.
- **Security & Privacy Surface:** Pure CSV parsing; no code execution.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `overall_normalized_accuracy = sum(normalized_matches.values()) / max(len(fields) * max(compared_rows, 1), 1)`.
- **Note:** Identity passthrough columns (4) and free-text justification columns (2) are included in `overall_normalized_accuracy` equally!

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `utils.collapse_whitespace` (`1.2`).
- **Forward Pointer Only:** Called by `claim_review_pipeline.py` (`5.5`), `cli.py evaluate-claims` (`7.1`), and `test_multimodal_evaluation.py` (`7.5`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Exact normalized match for all fields vs LLM-as-judge for free-text justifications — deterministic and reproducible, though free-text columns always score `0.0` exact accuracy.
- **Brutally Honest Code Audit:**
  1. `multimodal_evaluation.py:99-102`: `overall_normalized_accuracy` averages passthrough columns (always 100%) and free-text justifications (always 0%) together, inflating/distorting the single headline number.
  2. `multimodal_evaluation.py:49`: Compares by positional index rather than joining on `user_id` — if one row is missing in the middle, every subsequent row mismatches.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Evaluation:* **Why is `overall_normalized_accuracy` misleading on `claim_review_pipeline`?** → It gives equal weight to 4 trivial passthrough columns (1.0) and 2 free-text prose columns (0.0); per-field accuracy (`claim_status`, `issue_type`, `risk_flags` F1/Jaccard) is much more informative.
  2. *Edge Case:* **How does `_normalize_set_field` treat `"none"` vs `""`?** → Both normalize to empty tuple `()`, so they compare equal.
  3. *Debugging:* **What metric tells you immediately that a predicted CSV only contains 5 of 20 sample rows?** → `row_count_match: False` with `expected_rows: 20, predicted_rows: 5`.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m claim_orchestrator evaluate-claims --expected dataset/sample_claims.csv --predicted code/evaluation/sample_predictions.csv` and inspect `row_count_match` and per-field accuracy.
- **Rebuild-From-Scratch Target:** Add a Jaccard/F1 score helper for `risk_flags` on top of `_normalize_set_field`.
- **Suggested Bonus Test:** Verify `"none"` and `""` compare equal on `risk_flags`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. What does `_normalize_set_field("user_history_risk; none; user_history_risk")` return?
   <details><summary>Reveal Answer</summary>`("user_history_risk",)`.</details>
2. Which two columns are in `DEFAULT_SET_COLUMNS`?
   <details><summary>Reveal Answer</summary>`risk_flags` and `supporting_image_ids`.</details>
3. Why does `overall_normalized_accuracy` divide by `max(len(fields) * denominator, 1)`?
   <details><summary>Reveal Answer</summary>To prevent `ZeroDivisionError` when either the CSV has 0 rows or 0 columns.</details>
4. Pitch `multimodal_evaluation.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`multimodal_evaluation.py` is the set-aware CSV evaluator comparing predictions against labeled samples across exact and normalized metrics, treating `risk_flags` and `supporting_image_ids` as order-independent sets and flagging row-count or identity mismatches.</details>

