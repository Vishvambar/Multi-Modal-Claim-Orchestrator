# Level 5.2 — Claim Review Pipeline (Part B): Safe Path Resolution & Prompt Assembly

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 5.2 — Claim Review Pipeline (Part B): Safe Path Resolution & Prompt Assembly`
- **Strict Prerequisites:** `Level 2.1` (`image_utils.py`), `Level 3.1` (`multimodal_helpers.py`), `Level 3.2` (`configs/prompts/multimodal_*.md`), `Level 5.1`
- **Exact Source Scope:** `src/claim_orchestrator/claim_review_pipeline.py` (Lines 152–180 and Lines 238–285)
  - Functions: `_resolve_image_paths`, `_format_requirements_text`, `_build_review_prompt`
- **Mastery Outcomes:**
  1. Trace the 4-tuple returned by `_resolve_image_paths` (`relative_paths`, `existing_paths`, `missing_paths`, `blocked_paths`).
  2. Explain why `blocked_paths` is tracked separately from `missing_paths`.
  3. Trace the exact order of parts assembled by `_build_review_prompt`.

---

## Section 2: Plain-English Mental Model & Business "Why"
Part B is the **case-file assembler**:
1. `_resolve_image_paths` pulls every photo referenced in `image_paths` through `image_utils.resolve_safe_image_path()`, sorting each path into one of three bins: **valid on disk**, **missing**, or **blocked (unsafe traversal/URL/symlink)**.
2. `_format_requirements_text` formats the top-5 matching `evidence_requirements.csv` rules as a crisp bullet list.
3. `_build_review_prompt` staples together `system prompt` + optional `few_shot` + `Image IDs manifest` + formatted `review prompt`.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Separating `missing` vs `blocked` Paths:** A missing file (`images/test/c1/img_9.jpg` doesn't exist) is a **data completeness issue**; a blocked path (`../../etc/passwd`) is a **security/adversarial event** that must be logged and escalated distinctly in `audit_trail.jsonl`.
2. **Dual-Root Fallback (`base_dir` then `root`):** Lets contracts store paths relative to `images_base_dir` (`dataset/images/...`) OR relative to repo root (`challenge/current/dataset/images/...`) — BOTH strictly sandboxed via `resolve_safe_image_path`.
3. **Deterministic JSON Inside Prompts (`sort_keys=True`):** Keeps prompt strings byte-identical across runs for consistent LLM caching and hashing.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `config`, `raw_image_paths`, `row`, `claim_parse`, `history_row`, `requirements`, `image_ids`, `ORCH_USE_FEW_SHOT`, `ORCH_FEW_SHOT_PROMPT`.
- **Outputs:**
  - `_resolve_image_paths` → `(relative_paths, existing_paths, missing_paths, blocked_paths)`
  - `_format_requirements_text` → Markdown bullet string
  - `_build_review_prompt` → assembled prompt string
- **Business Invariants Enforced Here:**
  - No path escaping `base_dir` or `root` ever enters `existing_paths`.
  - If `requirements` is empty, `_format_requirements_text` returns `"No matching requirement rows were found."`.
- **Side Effects / Disk Writes:** Read-only prompt file reads and `stat()`/`exists()` checks.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 152–180
def _resolve_image_paths(
    config: ClaimReviewConfig, raw_image_paths: str
) -> tuple[list[str], list[Path], list[str], list[str]]:
    root = project_root()
    base_dir = resolve_path(config.images_base_dir, root)
    relative_paths = split_image_paths(raw_image_paths)
    existing_paths: list[Path] = []
    missing_paths: list[str] = []
    blocked_paths: list[str] = []
    for relative_path in relative_paths:
        try:
            candidate = resolve_safe_image_path(relative_path, base_dir)
        except ImageValidationError:
            blocked_paths.append(relative_path)
            continue
        if candidate.exists() and candidate.is_file():
            existing_paths.append(candidate)
            continue
        try:
            fallback = resolve_safe_image_path(relative_path, root)
        except ImageValidationError:
            blocked_paths.append(relative_path)
            continue
        if fallback.exists() and fallback.is_file():
            existing_paths.append(fallback)
        else:
            missing_paths.append(relative_path)
    return relative_paths, existing_paths, missing_paths, blocked_paths
```

```python
# Lines 238–285
def _format_requirements_text(requirements: list[dict[str, str]]) -> str:
    if not requirements:
        return "No matching requirement rows were found."
    lines = []
    for row in requirements:
        lines.append(
            f"- {row.get('requirement_id', 'unknown')}: applies_to={row.get('applies_to', '')}; minimum_image_evidence={row.get('minimum_image_evidence', '')}"
        )
    return "\n".join(lines)

def _build_review_prompt(config, row, *, claim_parse, history_row, requirements, image_ids) -> str:
    base = project_root()
    system_prompt = read_prompt(config.prompts.system, base=base)
    few_shot_prompt = ""
    if os.getenv("ORCH_USE_FEW_SHOT", "false").lower() in {"1", "true", "yes"}:
        few_shot_path = resolve_path(
            os.getenv("ORCH_FEW_SHOT_PROMPT", "configs/prompts/multimodal_few_shot.md"),
            base,
        )
        if few_shot_path.exists():
            few_shot_prompt = few_shot_path.read_text(encoding="utf-8").strip()
    review_prompt = read_prompt(config.prompts.review, base=base)
    body = review_prompt.format(
        task_summary=config.summary,
        row_json=json.dumps(row, ensure_ascii=False, sort_keys=True),
        claim_parse_json=json.dumps(claim_parse, ensure_ascii=False, sort_keys=True),
        history_json=json.dumps(history_row or {}, ensure_ascii=False, sort_keys=True),
        requirements_text=_format_requirements_text(requirements),
    )
    image_manifest = "Image IDs available for this row: " + (", ".join(image_ids) if image_ids else "none")
    prompt_parts = [system_prompt]
    if few_shot_prompt:
        prompt_parts.append(few_shot_prompt)
    prompt_parts.extend([image_manifest, body])
    return "\n\n".join(part for part in prompt_parts if part)
```

### Branch & Exception Matrix
| Line(s) | Condition / Exception | Trigger Input | Exact Action |
| --- | --- | --- | --- |
| `163–166` | `ImageValidationError` against `base_dir` | `"../../etc/passwd"` | Appends to `blocked_paths`, skips |
| `167–169` | `candidate.exists() and is_file()` | Normal image | Appends to `existing_paths` |
| `170–174` | `ImageValidationError` against `root` | Symlink escaping `root` | Appends to `blocked_paths` |
| `175–178` | `fallback.exists()` else missing | Non-existent relative path | Appends to `existing_paths` or `missing_paths` |
| `239–240` | `not requirements` | Empty list | Returns default `"No matching..."` sentence |
| `260–266` | `ORCH_USE_FEW_SHOT` truthy & file exists | `ORCH_USE_FEW_SHOT=true` | Injects few-shot prompt after system prompt |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (1 Valid Image + Few-Shot On)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `163–169` | `resolve_safe_image_path("images/case_1/img_1.jpg", base_dir)` | `existing=[<base>/images/case_1/img_1.jpg]` | Safe & present |
| 2 | `260–266` | `ORCH_USE_FEW_SHOT="true"` | `few_shot_prompt` loaded | Adds 3 precedent examples |
| 3 | `280–285` | Join `[system, few_shot, manifest, body]` | Full review prompt string | Ready for vision router |

### Trace B — Adversarial Path (`../../etc/passwd`)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `163` | `resolve_safe_image_path("../../etc/passwd", base_dir)` | Raises `ImageValidationError` | Traversal detected |
| 2 | `165–166` | `blocked_paths.append("../../etc/passwd"); continue` | `existing=[]`, `blocked=["../../etc/passwd"]` | Never touches filesystem or API |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Read-only; zero state mutation.
- **Resource / Latency Profile:** Re-reads prompt templates from disk per row (tiny `<3 KB` files, sub-millisecond on OS page cache).
- **Security & Privacy Surface:** Dual-sandboxed path resolution blocks traversal & symlinks. **Minor gap:** `image_ids` in `image_manifest` is computed from `raw_image_paths` rather than strictly valid `existing_paths`, so a missing image's ID could appear in `Image IDs available for this row:`.

---

## Section 8: Rule, Math, or Prompt Anatomy
- Assembly order: `[system_prompt, (optional few_shot_prompt), image_manifest, body]`. Standing rules appear first for strongest system-instruction priority.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `image_utils.{ImageValidationError, resolve_safe_image_path, split_image_paths}` (`2.1`), `prompts.read_prompt` (`6.6`), `utils.{project_root, resolve_path}` (`1.2`).
- **Forward Pointer Only:** Called by `run_claim_review` (`5.5`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Formatting one flat `prompt_text` string (passed as a `user` message to all providers) vs separate `system`/`user` roles — maximizes portability across Gemini, Groq, and OpenAI-compatible endpoints using one `VisionProvider.review_json(prompt_text, image_paths)` signature.
- **Brutally Honest Code Audit:**
  1. `claim_review_pipeline.py:258`: Prompt files are re-read from disk on every row (fine for 44 rows; simple caching would avoid redundant I/O at scale).
  2. `claim_review_pipeline.py:280`: If a row has 1 valid and 1 missing image, `image_ids` passed to `image_manifest` still lists the missing image ID unless filtered upstream.
  3. `claim_review_pipeline.py:260`: `ORCH_USE_FEW_SHOT` checks `{"1", "true", "yes"}` without `.strip()`.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Security:* **Why does `_resolve_image_paths` put `ImageValidationError` paths into `blocked_paths` instead of `missing_paths`?** → So security events (path traversal/symlink escape) trigger distinct audit-trail outcomes and escalation alerts rather than looking like routine missing photos.
  2. *Architecture:* **Why pass `system_prompt` inside a single `prompt_text` string?** → To keep a uniform provider interface across Gemini REST, Groq, and OpenAI-compatible APIs.
  3. *Debugging:* **What happens if `history_row` is `None` in `_build_review_prompt`?** → Line 272 substitutes `history_row or {}`, serializing `"{}"` cleanly instead of `"null"`.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Pass `"../../etc/passwd;images/missing.jpg"` to `_resolve_image_paths` and inspect the 4-tuple — verify `../../etc/passwd` lands in `blocked_paths` and `images/missing.jpg` lands in `missing_paths`.
- **Rebuild-From-Scratch Target:** Rewrite `_resolve_image_paths` (25 lines) enforcing single-root strict containment.
- **Suggested Bonus Test:** Verify `_format_requirements_text([])` returns `"No matching requirement rows were found."`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Name all 4 lists returned by `_resolve_image_paths`.
   <details><summary>Reveal Answer</summary>`(relative_paths, existing_paths, missing_paths, blocked_paths)`.</details>
2. What order does `_build_review_prompt` concatenate its sections?
   <details><summary>Reveal Answer</summary>`[system_prompt, optional few_shot_prompt, image_manifest, body]` joined by `"\n\n"`.</details>
3. Why does `_resolve_image_paths` validate `fallback` with `resolve_safe_image_path` too?
   <details><summary>Reveal Answer</summary>So the repo-root fallback can never bypass path-traversal or symlink containment checks.</details>
4. Pitch Part B in 30 seconds.
   <details><summary>Reveal Answer</summary>Part B safely resolves image paths (separating valid, missing, and security-blocked paths) and deterministically assembles the multimodal prompt from system rules, optional few-shot examples, image ID manifest, and formatted row context.</details>

