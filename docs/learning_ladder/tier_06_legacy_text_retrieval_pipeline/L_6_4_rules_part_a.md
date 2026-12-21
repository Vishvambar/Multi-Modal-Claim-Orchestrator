# Level 6.4 — `rules.py` (Part A): Field Kinds, Classifiers & Evidence Sentences

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.4 — rules.py (Part A): Field Kinds, Classifiers & Evidence Sentences`
- **Strict Prerequisites:** `Level 6.1` (`contracts.py`), `Level 6.3` (`retrieval.py`)
- **Exact Source Scope:** `src/claim_orchestrator/rules.py` (Lines 1–160)
  - Hint constants: `_STATUS_NAMES`, `_AREA_NAMES`, `_REQUEST_TYPE_NAMES`, `_RESPONSE_NAMES`, `_JUSTIFICATION_NAMES`, `_FEATURE_HINTS`, `_BUG_HINTS`, `_INVALID_HINTS`, `_MANUAL_REVIEW_HINTS`
  - Functions: `field_kind`, `_canonical_allowed`, `classify_request_type`, `infer_product_area`, `_scored_sentences`, `best_supporting_sentences`, `best_manual_review_sentence`
- **Mastery Outcomes:**
  1. Trace the 3-tier matching strategy of `_canonical_allowed` (exact → substring → token overlap).
  2. Explain how `best_supporting_sentences` scores overlap using multiset intersection (`min(q, s)`) and re-sorts selected sentences back into original reading order.

---

## Section 2: Plain-English Mental Model & Business "Why"
Part A of `rules.py` is the **deterministic triage desk** for support tickets: classifies ticket type (`feature_request`, `bug`, `invalid`, `product_issue`), infers product area from the query + top retrieved doc, and pulls the 2 most relevant sentences directly from the corpus without hallucinating.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Multiset Overlap (`sum(min(q[t], s[t]) for t in q)`):** Counts repeated matched terms fairly (capped by both query and sentence frequency).
2. **Double-Sort for Coherent Quotes:** First sort by `(-score, index)` to pick the top `limit` sentences; then re-sort by `index` so extracted quotes read in natural document order!

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- Pure deterministic functions — zero disk/network I/O.
- Returns canonical allowed enum strings (or `""` when `allowed_values` is empty), sentence lists, or `str | None`.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 11–41 (`field_kind`):** Maps contract field names into 6 canonical roles (`status`, `product_area`, `request_type`, `response`, `justification`, `other`).
- **Lines 43–67 (`_canonical_allowed`):** Empty → `allowed_values[0]`; exact lowercase → substring → highest token overlap.
- **Lines 70–88 (`classify_request_type`):** Checks `_FEATURE_HINTS`, `_BUG_HINTS`, `_INVALID_HINTS`, else `"product_issue"`, else `allowed_values[0]`.
- **Lines 91–116 (`infer_product_area`):** Scores each allowed area against `query + top_hit` tokens (`+3` bonus for exact phrase match); falls back to `"general"` when `best_score <= 0`.
- **Lines 119–159:** `_scored_sentences`, `best_supporting_sentences` (picks top `limit=2`, restores reading order), `best_manual_review_sentence` (requires both manual-review hint AND query-token overlap!).

| Line(s) | Condition | Trigger | Exact Action |
| --- | --- | --- | --- |
| `46–47` | Blank `candidate` | `""` | Returns `allowed_values[0]` |
| `54–57` | Substring match | `"bill"` vs `"billing"` | Returns `"billing"` |
| `114–115` | `best_score <= 0` and `"general"` allowed | No match | Returns `"general"` |
| `139–144` | `not scored` | Zero overlap | Returns first `limit` sentences |
| `154–158` | Hint + token overlap | Policy mentions manual review | Returns exact policy sentence |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `"I was charged twice"` + `billing_refunds.md` → `classify_request_type` returns `"bug"`, `infer_product_area` returns `"billing"`, `best_supporting_sentences` returns top 2 refund sentences in doc order.
- **Trace B (Fallback Path):** Unrelated query with zero token overlap → `best_score <= 0` → `infer_product_area` returns `"general"`.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Pure stdlib functions, sub-millisecond, zero crash risk except empty `allowed_values` handled cleanly everywhere.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `+3` phrase bonus inside `infer_product_area` (line 110) favors exact multi-word area names over single stray tokens.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `contracts` (`6.1`), `retrieval.tokenize` (`6.3`), `utils.split_sentences` (`1.2`).
- **Forward Pointer:** Part B (`6.5`), `llm.py` (`6.7`), `pipeline.py` (`6.10`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Extractive sentence quotes vs abstractive LLM summaries — zero hallucination risk!
- **Brutally Honest Code Audit:** `rules.py:56` (`candidate_lower in allowed_lower or allowed_lower in candidate_lower`) can over-match short words (`"in"` in `"billing"`).
- **3 MNC Interview Questions:**
  1. *Design:* **Why sort twice in `best_supporting_sentences`?** → First by relevance to select the best sentences, then by original index to preserve natural prose order.
  2. *Grounding:* **Why does `best_manual_review_sentence` require query-token overlap?** → Prevents escalating every ticket just because an unrelated paragraph in the doc mentions `"manual review"`.
  3. *Trade-Off:* **Why use heuristic `field_kind` mapping?** → Lets the legacy starter adapt to arbitrary unknown contract column names (`decision`/`route`/`status`).

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -c "from claim_orchestrator.rules import classify_request_type; print(classify_request_type('duplicate charge', ['bug','feature_request']))"`.
- **Rebuild-From-Scratch Target:** Rewrite `best_supporting_sentences()` (15 lines) with double-sorting.
- **Suggested Bonus Test:** Verify `best_manual_review_sentence` returns `None` when the manual-review sentence shares zero tokens with the query.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why does `best_supporting_sentences` sort selected sentences by `item[1]` after selecting top `limit`?
   <details><summary>Reveal Answer</summary>To restore their original reading order inside the source document.</details>
2. What bonus does `infer_product_area` award for an exact lowercase substring match?
   <details><summary>Reveal Answer</summary>`+3` (line 110).</details>
3. What does `best_manual_review_sentence` require besides a `_MANUAL_REVIEW_HINTS` match?
   <details><summary>Reveal Answer</summary>Non-empty token overlap between the query and that sentence (line 156).</details>
4. Pitch `rules.py` Part A in 30 seconds.
   <details><summary>Reveal Answer</summary>Part A provides role-agnostic field mapping, 3-tier enum canonicalization, keyword ticket classification, top-hit product-area inference, and extractive sentence selection grounded strictly in retrieved corpus chunks.</details>

