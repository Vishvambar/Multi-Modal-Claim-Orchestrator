# Level 5.4 — Claim Review Pipeline (Part D): Deterministic `verify_claim_output` Gate & Reporting

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 5.4 — Claim Review Pipeline (Part D): Deterministic verify_claim_output Gate & Reporting`
- **Strict Prerequisites:** `Level 5.3`
- **Exact Source Scope:** `src/claim_orchestrator/claim_review_pipeline.py` (Lines 183–235 and Lines 624–728)
  - Functions: `verify_claim_output` (183–235), `_render_claim_review_transcript` (624–641), `_estimate_tokens_from_text` (644–645), `_display_path` (648–652), `_update_evaluation_report` (655–728)
- **Mastery Outcomes:**
  1. Trace all 4 checks inside `verify_claim_output` and how each violation is recorded for `audit_trail.jsonl`.
  2. Explain why `_update_evaluation_report` computes cost from `ORCH_ASSUMED_INPUT_USD_PER_M` and `ORCH_ASSUMED_OUTPUT_USD_PER_M`.
  3. Explain why `_display_path` catches `ValueError` for temp contracts outside `project_root()`.

---

## Section 2: Plain-English Mental Model & Business "Why"
Even after Part C normalizes a row, Part D acts as the **final quality-assurance stamp** right before the row is written to `output.csv`:
- **`verify_claim_output`:** An independent pure-Python checklist mirroring `configs/prompts/multimodal_verify.md` — checks image IDs, contract enums, blocked-path flags, and status/severity invariants, returning *both* the corrected row and a list of exact violations!
- **`_render_claim_review_transcript` & `_update_evaluation_report`:** Auto-generates human-readable Markdown summaries and operational cost/token reports after every run.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Defense-in-Depth Verification Gate:** Even if a future refactor introduces a bug inside `_normalize_claim_review_output`, `verify_claim_output` catches illegal image IDs, bad enums, or `severity=high` on `not_enough_information` before persistence.
2. **Violation List Return Pattern:** Returning `(verified_row, violations)` keeps the gate pure while letting the orchestrator log every correction into `audit_trail.jsonl`.
3. **Safe Relative Path Formatting:** `path.relative_to(root)` raises `ValueError` if `path` is in `/tmp/` — `_display_path` falls back cleanly to `str(path)`.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `output_row: dict[str, str]`, `config`, `available_image_ids`, `blocked_paths` (for `verify_claim_output`); `stats`, `evaluation`, `runtime_seconds` (for `_update_evaluation_report`).
- **Outputs:** `(verified_dict, list_of_violation_strings)`, Markdown transcript, or updated `evaluation/evaluation_report.md`.
- **Business Invariants Enforced Here:**
  - `verify_claim_output` never mutates caller's `output_row` (`verified = dict(output_row)`).
  - Blocked paths **always** force `manual_review_required`.
  - `valid_image="false"` **always** forces `evidence_standard_met="false"` and `claim_status="not_enough_information"`.
  - `claim_status="not_enough_information"` **always** forces `severity="unknown"`.
- **Side Effects / Disk Writes:** `_update_evaluation_report` atomically overwrites `<root>/evaluation/evaluation_report.md` via `write_text`.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 183–235 (verify_claim_output)
def verify_claim_output(
    output_row: dict[str, str],
    *,
    config: ClaimReviewConfig,
    available_image_ids: list[str],
    blocked_paths: list[str],
) -> tuple[dict[str, str], list[str]]:
    violations: list[str] = []
    verified = dict(output_row)
    allowed_id_set = set(available_image_ids)

    # 1. Verify supporting_image_ids are strictly a subset of input image IDs.
    raw_ids = verified.get("supporting_image_ids", "none")
    if raw_ids != "none":
        parts = [part.strip() for part in raw_ids.split(";") if part.strip()]
        invalid_ids = [part for part in parts if part not in allowed_id_set]
        if invalid_ids:
            violations.append(f"removed_invalid_image_ids:{','.join(invalid_ids)}")
            kept = [part for part in parts if part in allowed_id_set]
            verified["supporting_image_ids"] = ";".join(sorted(dict.fromkeys(kept))) or "none"

    # 2. Enforce allowed enum values across all contract fields.
    for field in config.output_fields:
        if not field.allowed_values or field.name == "risk_flags":
            continue
        val = verified.get(field.name, "")
        if val not in field.allowed_values:
            violations.append(f"invalid_enum:{field.name}={val}")
            if "unknown" in field.allowed_values:
                verified[field.name] = "unknown"
            elif "not_enough_information" in field.allowed_values:
                verified[field.name] = "not_enough_information"

    # 3. Ensure blocked/unsafe image paths always carry manual_review_required.
    if blocked_paths:
        violations.append(f"blocked_unsafe_paths:{len(blocked_paths)}")
        verified["risk_flags"] = normalize_risk_flags(
            [verified.get("risk_flags", "none"), "manual_review_required"]
        )

    # 4. Enforce status/severity/evidence invariants.
    if verified.get("valid_image") == "false":
        if verified.get("evidence_standard_met") != "false":
            verified["evidence_standard_met"] = "false"
            violations.append("enforced_evidence_false_for_invalid_image")
        if verified.get("claim_status") != "not_enough_information":
            verified["claim_status"] = "not_enough_information"
            violations.append("enforced_nei_for_invalid_image")
    if verified.get("claim_status") == "not_enough_information":
        if verified.get("severity") != "unknown":
            verified["severity"] = "unknown"
            violations.append("enforced_unknown_severity_for_nei")

    return verified, violations
```

```python
# Lines 624–728 (transcript, helpers & operational report)
def _render_claim_review_transcript(contract_name: str, rows: list[dict[str, Any]]) -> str: ...
def _estimate_tokens_from_text(text: str) -> int:
    return max(1, len(text) // 4)
def _display_path(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)
def _update_evaluation_report(*, root, config, rows_processed, image_count, stats, evaluation, runtime_seconds) -> None:
    # Computes cost = (prompt_tokens/1M * input_price) + (completion_tokens/1M * output_price)
    # Writes 5-section Markdown report to root/evaluation/evaluation_report.md
```

### Branch & Exception Matrix
| Line(s) | Condition / Check | Trigger Input | Exact Action / Violation Tag |
| --- | --- | --- | --- |
| `197–202` | `invalid_ids` non-empty | `"img_1;hallucinated"` | Removes bad ID; `removed_invalid_image_ids:...` |
| `205–214` | `val not in field.allowed_values` | `issue_type="broken_screen"` | Clamps to `"unknown"` / `"not_enough_information"` |
| `217–221` | `if blocked_paths:` | `["../evil.jpg"]` | Adds `manual_review_required`; `blocked_unsafe_paths:1` |
| `224–230` | `valid_image == "false"` | Invalid image with `supported` | Forces `evidence=false` & `NEI` |
| `231–234` | `NEI` & `severity != "unknown"` | `NEI` + `high` | Forces `severity="unknown"` |
| `649–652` | `ValueError` in `relative_to` | `/tmp/contract.toml` | Returns absolute `str(path)` |
| `694–702` | `if evaluation:` | Labeled sample run | Renders Markdown accuracy table |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Clean Verified Row)
| Step | Line(s) | Check | State | Violations |
| --- | --- | --- | --- | --- |
| 1 | `194–202` | Image IDs | `"img_1"` ∈ `{"img_1"}` | `[]` |
| 2 | `205–214` | Enum check | All allowed | `[]` |
| 3 | `217–221` | Blocked paths | Empty | `[]` |
| 4 | `224–234` | Invariants | All satisfied | `[]` (audit outcome: `"passed"`) |

### Trace B — Adversarial Path (Hallucinated ID + Invalid Enum + Blocked Path + Bad Severity)
| Step | Line(s) | Input | Output | Violation Recorded |
| --- | --- | --- | --- | --- |
| 1 | `197–202` | `"img_1;ghost"` | `"img_1"` | `removed_invalid_image_ids:ghost` |
| 2 | `208–212` | `issue_type="broken_screen"` | `"unknown"` | `invalid_enum:issue_type=broken_screen` |
| 3 | `217–221` | `blocked_paths=["../evil.jpg"]` | adds `manual_review_required` | `blocked_unsafe_paths:1` |
| 4 | `231–234` | `NEI` + `severity="high"` | `severity="unknown"` | `enforced_unknown_severity_for_nei` |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** `verify_claim_output` is pure; `_update_evaluation_report` writes atomically via `write_text`.
- **Resource / Latency Profile:** Sub-millisecond.
- **Security & Privacy Surface:** Final defense preventing hallucinated IDs or invalid enums from reaching `output.csv`.

---

## Section 8: Rule, Math, or Prompt Anatomy
- Cost formula (lines 670–672): `cost = (input_tokens / 1_000_000) * input_price_per_m + (output_tokens / 1_000_000) * output_price_per_m`.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `normalize_risk_flags` (`3.1`), `write_text` (`1.3`), `stable_json` (`1.2`).
- **Forward Pointer Only:** Called by `run_claim_review` (`5.5`) and tested in `test_claim_review_integration.py` (`7.5`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Pure-Python `verify_claim_output` vs second LLM judge — deterministic, instant, zero token cost, and catches exact schema/ID violations 100% of the time.
- **Brutally Honest Code Audit:**
  1. `claim_review_pipeline.py:206`: `if not field.allowed_values or field.name == "risk_flags": continue` skips verifying semicolon-delimited `risk_flags` inside `verify_claim_output` (relying on Part C's `_filter_allowed_risk_flags`).
  2. `claim_review_pipeline.py:728`: `_update_evaluation_report` unconditionally overwrites `evaluation/evaluation_report.md` even on small `--max-rows 2` smoke runs!
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why keep `verify_claim_output` separate from `_normalize_claim_review_output`?** → Separation of concerns + auditability: normalization adapts raw model text, while the verify gate enforces hard contract invariants and logs exact violation codes.
  2. *Testing:* **Why does `verify_claim_output` return `(verified, violations)` instead of just `verified`?** → Returning violations makes silent repairs observable in `audit_trail.jsonl` and directly testable.
  3. *Debugging:* **What happens when a smoke test runs with `--max-rows 3`?** → It overwrites `evaluation/evaluation_report.md` with the 3-row stats — a real operational footgun worth gating behind a flag.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_claim_review_integration.py -k test_verify_claim_output -v`.
- **Rebuild-From-Scratch Target:** Rewrite `verify_claim_output` adding explicit semicolon `risk_flags` validation.
- **Suggested Bonus Test:** Assert `verify_claim_output` preserves caller's `output_row` unmodified.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why does `verify_claim_output` start with `verified = dict(output_row)`?
   <details><summary>Reveal Answer</summary>So it returns a new verified copy without mutating the caller's dictionary.</details>
2. Which field is skipped in `verify_claim_output`'s enum loop, and why?
   <details><summary>Reveal Answer</summary>`risk_flags` (line 206), because it is a semicolon-delimited set rather than a single enum value.</details>
3. Why does `_display_path` wrap `relative_to(root)` in `try/except ValueError`?
   <details><summary>Reveal Answer</summary>Temp contracts (e.g., `/tmp/contract.toml`) live outside `project_root()`, where `relative_to` raises `ValueError`.</details>
4. Pitch Part D in 30 seconds.
   <details><summary>Reveal Answer</summary>Part D is the deterministic QA gate (`verify_claim_output`) checking image IDs, enums, blocked paths, and status/severity invariants while emitting exact violation tags, followed by transcript rendering and atomic `evaluation_report.md` generation.</details>

