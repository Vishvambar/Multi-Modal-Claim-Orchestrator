# Level 6.6 — `prompts.py` & Legacy Prompt Templates (`system.md`, `solve.md`, `verify.md`)

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.6 — prompts.py & Legacy Prompt Templates`
- **Strict Prerequisites:** `Level 6.1` (`contracts.py`)
- **Exact Source Scope:**
  - `src/claim_orchestrator/prompts.py` (Lines 1–51 — entire file)
  - `configs/prompts/system.md` (Lines 1–8), `configs/prompts/solve.md` (Lines 1–17), `configs/prompts/verify.md` (Lines 1–3)
- **Mastery Outcomes:**
  1. Trace how `build_messages` constructs `(system_prompt, user_prompt)` with numbered evidence blocks.
  2. Note that `read_prompt` is reused by **both** the legacy pipeline and the multimodal pipeline (`Level 5.2`).

---

## Section 2: Plain-English Mental Model & Business "Why"
`prompts.py` is the **mail-merge engine** for the legacy text-retrieval pipeline — pasting the retrieved BM25 evidence chunks, row JSON, and allowed output schema directly into `solve.md`.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Numbered Evidence Grounding (`[1] score=... source=...`):** Giving every retrieved chunk an index, score, and source path lets the LLM cite grounded evidence rather than memorizing facts.
2. **Tuple Return `(system_prompt, user_prompt)`:** Clean separation matching OpenAI/Anthropic chat message roles.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `contract`, `row`, `query`, `hits`, `base: Path`.
- **Outputs:** `tuple[str, str]` (`system_prompt`, `user_prompt`).
- **Side Effects:** Read-only template loads.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 10–11 (`read_prompt`):** Calls `resolve_path(path_like, base).read_text(encoding="utf-8")`.
- **Lines 14–19 (`build_output_schema`):** Formats `- {name}: {description}. Allowed values: ...`.
- **Lines 22–30 (`build_evidence_block`):** Returns `"No evidence found."` if empty, else numbered `[index] score=... source=...\n{text}` sections.
- **Lines 33–51 (`build_messages`):** Formats `solve.md`'s 6 placeholders (`contract_summary`, `output_schema`, `row_json`, `query`, `evidence_block`, `output_field_names`).

| Line(s) | Condition | Trigger | Exact Action |
| --- | --- | --- | --- |
| `17` | `if field.allowed_values` | Enum vs free-text field | Appends allowed values clause |
| `23–24` | `not hits` | Empty retrieval | Returns `"No evidence found."` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** 2 BM25 hits → `build_evidence_block` renders `[1] ... \n\n [2] ...` → returns `(system, formatted_solve)`.
- **Trace B (Empty Evidence):** `hits=[]` → `evidence_block = "No evidence found."` → prompt still renders cleanly.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Pure read-only template formatting, sub-millisecond. If `solve.md` misses a placeholder key, `.format()` raises `KeyError` immediately.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `system.md`: enforces corpus-only answers, no unsupported guesses, valid JSON only.
- `verify.md`: 3-line checklist (allowed labels, no contradictions, escalate if weak).

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `contracts.{ChallengeContract, RetrievalHit}` (`6.1`), `utils.resolve_path` (`1.2`).
- **Forward Pointer:** `read_prompt` used by `claim_review_pipeline.py` (`5.2`); `build_messages` used by `llm.py` (`6.7`, `6.8`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Plain Python `str.format()` vs Jinja2 — zero dependency overhead for simple flat substitution.
- **Brutally Honest Code Audit:** `verify.md` (3 lines) is hashed in `pipeline.py` manifest but never sent to an LLM (same pattern as `multimodal_verify.md`).
- **3 MNC Interview Questions:**
  1. *Prompting:* **Why sort `row_json` keys (`sort_keys=True`) inside prompts?** → Deterministic prompt strings improve caching and reproducibility.
  2. *Debugging:* **What happens if a custom `solve.md` contains a literal `{example}` JSON block?** → `str.format()` treats it as a placeholder and raises `KeyError` unless doubled as `{{example}}`.
  3. *Architecture:* **Why separate `read_prompt` from `build_messages`?** → Allows the multimodal pipeline to reuse `read_prompt` directly without dragging in legacy `RetrievalHit` formatting.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Inspect `configs/prompts/solve.md` and list all 6 `{placeholders}` matching `prompts.py:43-50`.
- **Rebuild-From-Scratch Target:** Rewrite `build_evidence_block()` (10 lines).
- **Suggested Bonus Test:** Assert `build_evidence_block([]) == "No evidence found."`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. What does `build_evidence_block([])` return?
   <details><summary>Reveal Answer</summary>`"No evidence found."` (line 24).</details>
2. Which function in `prompts.py` is shared with `claim_review_pipeline.py`?
   <details><summary>Reveal Answer</summary>`read_prompt` (line 10).</details>
3. How many placeholders does `build_messages` pass into `solve_prompt.format(...)`?
   <details><summary>Reveal Answer</summary>Six: `contract_summary`, `output_schema`, `row_json`, `query`, `evidence_block`, `output_field_names`.</details>
4. Pitch `prompts.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`prompts.py` loads UTF-8 prompt templates safely and renders deterministic `(system, user)` messages with numbered BM25 evidence blocks and explicit contract schemas.</details>

