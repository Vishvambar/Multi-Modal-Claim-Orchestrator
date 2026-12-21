# Level 6.5 — `rules.py` (Part B): Escalation Gate & `finalize_values`

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.5 — rules.py (Part B): Escalation Gate & finalize_values`
- **Strict Prerequisites:** `Level 6.4`
- **Exact Source Scope:** `src/claim_orchestrator/rules.py` (Lines 161–312)
  - Functions: `find_escalation_reasons`, `_status_default`, `build_direct_response`, `build_direct_justification`, `build_escalation_response`, `build_escalation_justification`, `finalize_values`
- **Mastery Outcomes:**
  1. List all 4 escalation triggers inside `find_escalation_reasons`.
  2. Explain why `finalize_values` **overrides** LLM-supplied `status`, `product_area`, and `request_type` when policy gates fire.

---

## Section 2: Plain-English Mental Model & Business "Why"
Part B is the **compliance officer who holds final veto power** over the legacy text pipeline: if a query hits a risky keyword (like `"lawyer"` or `"fraud"`), lacks strong corpus evidence, asks for an unsupported feature, or retrieves a doc requiring manual review, `finalize_values` forces `status="escalated"` and writes a grounded explanation — never letting an LLM wing it.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Deterministic Policy Override:** Separating draft generation (`provider.generate`) from final decisioning (`finalize_values`) guarantees business rules always win over probabilistic model outputs.
2. **Order-Preserving Deduplication:** `seen: set[str]` + `deduped.append(...)` keeps escalation reasons deterministic without repeating `"evidence was below the confidence threshold"` twice.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- Pure functions; `finalize_values` returns a complete `dict[str, str]` covering every `field.name` in `contract.output_fields`, strictly clamped to `field.allowed_values`.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 161–194 (`find_escalation_reasons`):** Checks (1) `contract.rules.escalation_keywords`, (2) `not hits or hits[0].score < min_evidence_score`, (3) feature request with no `"feature"`/`"request"` in top hit, (4) `best_manual_review_sentence`. Deduplicates preserving order.
- **Lines 197–210 (`_status_default`):** Searches preferred substrings (`escalated/reply/replied` vs `replied/reply/resolved`).
- **Lines 213–249:** Grounded direct & escalation response/justification builders referencing `Path(hits[0].source_path).name`.
- **Lines 252–312 (`finalize_values`):** Fills missing drafts from deterministic builders AND enforces `allowed_values` + escalation overrides on `status`, `product_area`, `request_type`.

| Line(s) | Condition | Trigger | Exact Action |
| --- | --- | --- | --- |
| `168–170` | Escalation keyword match | `"refund lawyer"` | Adds `matched keyword '...'` |
| `172–173` | No hits or score `< min_evidence_score` | Weak retrieval | Adds low-confidence reason |
| `175–178` | Feature hint absent from top hit | Unsupported wishlist | Adds low-confidence reason |
| `180–182` | Manual review sentence found | Policy requires escalation | Adds manual-review reason |
| `290–308` | `field.allowed_values` non-empty | Any enum field | Overrides `status`/`product_area`/`request_type` deterministically |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** Direct billing question, no escalation reasons → `finalize_values` emits `status="replied"`, `product_area="billing"`, grounded quote + justification.
- **Trace B (Escalation Path):** Query contains `"chargeback"` (escalation keyword) → `find_escalation_reasons` returns non-empty → `finalize_values` forces `status="escalated"` and grounded escalation message.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Pure stdlib, sub-millisecond, zero writes. Prevents hallucinated replies on unsupported/high-risk queries.

---

## Section 8: Rule, Math, or Prompt Anatomy
- Notice `finalize_values` checks `if escalated and "evidence was below the confidence threshold" in escalation_reasons` to force `product_area="general"` when evidence is too weak to classify.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** Part A (`6.4`).
- **Forward Pointer:** `llm.py` (`6.7`), `pipeline.py` (`6.10`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Hard override in `finalize_values` guarantees 100% policy compliance, even if an LLM draft disagrees.
- **Brutally Honest Code Audit:** `rules.py:291` ignores the LLM's drafted `status` completely whenever `field.allowed_values` is set — intentional for deterministic baseline safety, worth remembering if someone wonders why a live LLM status never appears.
- **3 MNC Interview Questions:**
  1. *Architecture:* **Why does `find_escalation_reasons` run BEFORE `provider.generate`?** → Escalated tickets skip the LLM call entirely (saving tokens and preventing hallucination).
  2. *Safety:* **What are the 4 triggers that escalate a ticket?** → Keyword match, low/missing evidence score, unsupported feature request, and manual-review policy sentence.
  3. *Debugging:* **Why could `"evidence was below the confidence threshold"` be appended twice before deduplication?** → Both lines 173 and 178 can append the same string on an unmatched feature request; lines 184–190 deduplicate it.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_demo_pipeline.py -v` and inspect `artifacts/runs/latest/output.csv`.
- **Rebuild-From-Scratch Target:** Rewrite `find_escalation_reasons` (25 lines) from scratch.
- **Suggested Bonus Test:** Verify a feature request matching a doc without `"feature"`/`"request"` triggers escalation.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. How many distinct escalation checks are inside `find_escalation_reasons`?
   <details><summary>Reveal Answer</summary>Four: escalation keywords, low/missing evidence score, unsupported feature request, and manual-review policy sentence.</details>
2. When `escalated=True` and confidence is low, what is `product_area` forced to if `"general"` is allowed?
   <details><summary>Reveal Answer</summary>`"general"` (lines 266–273 and 295–302).</details>
3. Why does `build_direct_justification` use `Path(hits[0].source_path).name`?
   <details><summary>Reveal Answer</summary>To emit a concise citation like `billing_refunds.md` instead of a full relative path.</details>
4. Pitch `rules.py` Part B in 30 seconds.
   <details><summary>Reveal Answer</summary>Part B is the deterministic escalation gate and finalizer: it detects 4 risk/confidence conditions, builds grounded direct or escalation messages, and overrides draft enum fields to guarantee contract compliance.</details>

