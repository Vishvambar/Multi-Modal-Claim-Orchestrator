# Level 5.3 — Claim Review Pipeline (Part C): Normalization, Business Rules & Conservative Fallback

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 5.3 — Claim Review Pipeline (Part C): Normalization, Business Rules & Conservative Fallback`
- **Strict Prerequisites:** `Level 5.2`
- **Exact Source Scope:** `src/claim_orchestrator/claim_review_pipeline.py` (Lines 288–621)
  - Helpers: `_bool_string`, `_normalize_allowed`, `_normalize_supporting_image_ids`, `_infer_issue_type_from_text`, `_risk_flags_to_list`, `_join_risk_flags`, `_filter_allowed_risk_flags`
  - Core functions: `_claim_review_fallback`, `_normalize_claim_review_output`
- **Mastery Outcomes:**
  1. Trace every deterministic invariant enforced inside `_normalize_claim_review_output`.
  2. Explain why `supporting_image_ids == "none"` downgrades `supported`/`contradicted` claims to `not_enough_information`.
  3. Spot how `_normalize_claim_review_output` handles synonym mapping, severity clamping, and `manual_review_required` cleanup.

---

## Section 2: Plain-English Mental Model & Business "Why"
Even the best vision LLM occasionally returns slightly messy output: `"Yes"` instead of `"true"`, `"approved"` instead of `"supported"`, a hallucinated image ID `"img_99"`, or `"severity": "high"` on a claim it just marked `"not_enough_information"`.

Part C is the **strict insurance adjuster's red pen**: it takes raw model JSON and deterministically clamps, cross-checks, and enforces every business policy invariant before the row is allowed near `output.csv`.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Defense Against LLM Hallucination:** Never trust raw LLM labels directly — always clamp against `contract.toml` `allowed_values` and intersect `supporting_image_ids` with `set(available_image_ids)`.
2. **Synonym Mapping Table:** Mapping `"approved"/"yes"` → `"supported"`, `"rejected"/"denied"` → `"contradicted"`, `"insufficient"/"unknown"` → `"not_enough_information"` rescues recoverable formatting quirks cleanly.
3. **Invariant Cascading (Top-Down Order Matters!):**
   - `valid_image == "false"` → forces `evidence_standard_met="false"`, `claim_status="not_enough_information"`, `supporting_ids="none"`, `severity="unknown"`.
   - `evidence_standard_met == "false"` → forces `claim_status="not_enough_information"`, `severity="unknown"`.
   - `claim_status == "not_enough_information"` → forces `severity="unknown"`.
   - `require_explicit_supporting_image_ids` + `supporting_ids == "none"` on `supported`/`contradicted` → downgrades to `not_enough_information` + adds `manual_review_required`.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** Raw `model_output: dict[str, Any]`, original `row`, `config`, `available_image_ids`, `history_flags`, `parsed_issue_type`, `parsed_object_part`, optional `provider_error` / `missing_paths`.
- **Outputs:** Complete 14-column `dict[str, str]` matching `REQUIRED_COLUMNS` with all identity columns copied verbatim from `row` (raw input preserved immutably!).
- **Side Effects / Disk Writes:** Pure function — **except** note a subtle mutation bug at lines 455–463 (`risk_flags_raw.append(...)` mutates `model_output["risk_flags"]` in place if it's a list!).

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

### Low-Level Normalizers (Lines 288–375)
- `_bool_string(value)`: `True` / `"true"` / `"1"` / `"yes"` → `"true"`, else `"false"`.
- `_normalize_allowed(value, allowed_values, fallback)`: exact lowercase match → synonym map (only when `"supported"` is in `allowed_values`) → substring match → `fallback`.
- `_normalize_supporting_image_ids(value, available_ids)`: handles list or semicolon string, filters strictly to `available_ids`, deduplicates, sorts, defaults to `"none"`.
- `_infer_issue_type_from_text(text)`: 10-way keyword scan across `claim_text + evidence_reason + justification`.
- `_risk_flags_to_list` / `_join_risk_flags` / `_filter_allowed_risk_flags`: canonical set conversion clamping to contract `allowed_values` (excluding `"none"`).

### `_claim_review_fallback` (Lines 378–425)
- Emits safe conservative row: `evidence_standard_met="false"`, `claim_status="not_enough_information"`, `supporting_image_ids="none"`, `severity="unknown"`, `risk_flags = history_flags + ["manual_review_required"]`.
- Preserves raw identity fields verbatim and clamps `parsed_issue_type` / `parsed_object_part` to valid enums.

### `_normalize_claim_review_output` (Lines 428–621)
- Extracts `allowed_*` lists from `config.find_field(...)` and `OBJECT_PARTS_BY_OBJECT[claim_object]`.
- Merges `history_flags`, model `risk_flags`, and `manual_review_required` when `provider_error` or `missing_paths` is non-empty.
- Normalizes `valid_image`, `supporting_ids`, `evidence_standard_met`, `issue_type`, `object_part`, `claim_status`, `severity`.
- Runs the cascading business invariants (lines 513–534).
- Fills default `evidence_reason` and `justification` if model returned blank strings (lines 536–544).
- Runs issue-type text consistency check (lines 546–568) when `claim_status != "contradicted"`.
- Promotes `supported` claims with `severity` in `{"none", "unknown"}` to `"medium"` (if `deep/shatter/crushed/broken`) else `"low"` (lines 570–577).
- Cleans redundant `manual_review_required` on confident `supported`/`contradicted` claims that have no high-risk flags (`possible_manipulation`, `non_original_image`, `text_instruction_present`, `wrong_object`, `wrong_object_part`, `claim_mismatch`) (lines 579–595).
- Clamps final `risk_flags` to contract allow-list (line 597) and returns exact 14-key dict.

### Branch & Exception Matrix
| Line(s) | Condition | Trigger Input | Exact Action |
| --- | --- | --- | --- |
| `302–312` | Synonym table | `"approved"` | Maps to `"supported"` |
| `314–317` | Substring match | `"rear_bumper dent"` | Matches first containing allowed value |
| `513–517` | `valid_image == "false"` | Corrupt/blocked photo | Forces `evidence=false`, `NEI`, `ids=none`, `severity=unknown` |
| `518–520` | `evidence_standard_met == "false"` | Insufficient angle | Forces `NEI`, `severity=unknown` |
| `522–525` | `NEI` / `contradicted` high severity | `contradicted` + `high` | `NEI→unknown`; `contradicted→low` |
| `527–534` | `require_explicit_supporting_image_ids` & `ids=="none"` | `supported` with no image IDs | Downgrades to `NEI` + `manual_review_required` |
| `546–568` | Issue-type text check | `issue_type="unknown"` + `"dent"` in text | Infers `"dent"` (skipped if `contradicted`) |
| `570–577` | `supported` & severity `none`/`unknown` | `"deep crack"` | Sets `"medium"`, else `"low"` |
| `588–595` | `manual_review_required` + clean `supported`/`contradicted` | No high-risk flags | Removes redundant `manual_review_required` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Messy Model Output Rescued Cleanly)
| Step | Line(s) | Field | Raw → Normalized | Why |
| --- | --- | --- | --- | --- |
| 1 | `302–312` | `claim_status` | `"approved"` → `"supported"` | Synonym table |
| 2 | `321–329` | `supporting_image_ids` | `["img_1", "img_99"]` → `"img_1"` | Drops hallucinated `img_99` |
| 3 | `570–577` | `severity` | `"unknown"` → `"medium"` | `"deep"` in justification |
| 4 | `597` | `risk_flags` | `["fake_flag"]` → `"none"` | Filtered to contract allow-list |

### Trace B — Adversarial Path (`supported` With No Valid Image IDs)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `321–329` | `supporting_ids` = `["img_fake"]` | `"none"` | No IDs exist in input row |
| 2 | `527–534` | `require_explicit_supporting_image_ids` rule fires | `evidence=false`, `claim_status="not_enough_information"`, `severity="unknown"`, adds `manual_review_required` | Blocks ungrounded approval! |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Pure in-memory transform (zero disk I/O).
- **Resource / Latency Profile:** Sub-millisecond per row.
- **Security & Privacy Surface:** Strips hallucinated image IDs and unauthorized risk flags. Preserves `user_id`, `image_paths`, `user_claim`, `claim_object` immutably.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `high_review_risks` (lines 580–587): `{"possible_manipulation", "non_original_image", "text_instruction_present", "wrong_object", "wrong_object_part", "claim_mismatch"}` — any of these prevents auto-clearing `manual_review_required`.
- Severity promotion keywords (line 575): `["deep", "shatter", "crushed", "broken"]` → `"medium"`, otherwise `"low"`.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `OBJECT_PARTS_BY_OBJECT` (`5.1`), `normalize_risk_flags` (`3.1`).
- **Forward Pointer Only:** Called by `run_claim_review` (`5.5`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Deterministic post-processing rules vs retrying the LLM on minor formatting quirks — zero extra API cost and 100% schema guarantees.
- **Brutally Honest Code Audit:**
  1. `claim_review_pipeline.py:456-463`: `risk_flags_raw.append("manual_review_required")` mutates `model_output["risk_flags"]` **in place** when it's a Python list! Copy with `list(risk_flags_raw)` before appending.
  2. `claim_review_pipeline.py:314-317`: Substring check `candidate in item_lower or item_lower in candidate` can over-match short strings (e.g., `"no"` matching `"none"`).
  3. `claim_review_pipeline.py:550-561`: `issue_mentions` duplicates `multimodal_helpers.ISSUE_TYPE_KEYWORDS` (maintenance drift risk).
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why enforce invariants like `valid_image=false → NEI` in Python instead of only in the prompt?** → Prompts are probabilistic; Python rules are deterministic hard guarantees.
  2. *Edge Case:* **What happens if a model says `claim_status="supported"` with `supporting_image_ids=["img_99"]` (not in input)?** → `_normalize_supporting_image_ids` strips `img_99` → `"none"`, which triggers the `require_explicit_supporting_image_ids` gate downgrading the claim to `not_enough_information` + `manual_review_required`.
  3. *Debugging:* **Spot the subtle mutation bug in `_normalize_claim_review_output`.** → Lines 456–463 call `.append()` directly on `model_output["risk_flags"]` instead of copying the list first.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Pass `{"claim_status": "supported", "supporting_image_ids": ["ghost"], "valid_image": True, "evidence_standard_met": True}` to `_normalize_claim_review_output` and verify it downgrades to `not_enough_information` + `manual_review_required`.
- **Rebuild-From-Scratch Target:** Rewrite `_normalize_supporting_image_ids()` and `_filter_allowed_risk_flags()` (25 lines).
- **Suggested Bonus Test:** Assert `_normalize_claim_review_output` does not mutate the caller's `model_output["risk_flags"]` list (watch it fail today — proving the audit finding!).

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. What are the 4 fields forced when `valid_image == "false"`?
   <details><summary>Reveal Answer</summary>`evidence_standard_met="false"`, `claim_status="not_enough_information"`, `supporting_image_ids="none"`, `severity="unknown"`.</details>
2. Which 6 flags belong to `high_review_risks` and prevent stripping `manual_review_required`?
   <details><summary>Reveal Answer</summary>`possible_manipulation`, `non_original_image`, `text_instruction_present`, `wrong_object`, `wrong_object_part`, `claim_mismatch`.</details>
3. Why does `_normalize_allowed` only apply the synonym map when `"supported"` is in `allowed_values`?
   <details><summary>Reveal Answer</summary>To restrict `"approved"`/`"rejected"` synonym mapping strictly to `claim_status`, preventing collisions with other enum fields.</details>
4. Pitch Part C in 30 seconds.
   <details><summary>Reveal Answer</summary>Part C deterministically converts raw LLM JSON into a strict 14-column schema: clamping enums, filtering hallucinated image IDs, enforcing cascading business invariants, promoting safe fallbacks, and clearing redundant manual-review flags only on clean verified decisions.</details>

