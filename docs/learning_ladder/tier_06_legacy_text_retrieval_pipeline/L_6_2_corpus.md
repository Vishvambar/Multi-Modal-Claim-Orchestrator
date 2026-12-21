# Level 6.2 — `corpus.py`: Markdown/Text Corpus Loading & Sentence-Aware Chunking

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.2 — corpus.py: Markdown/Text Corpus Loading & Sentence-Aware Chunking`
- **Strict Prerequisites:** `Level 6.1` (`contracts.py`)
- **Exact Source Scope:** `src/claim_orchestrator/corpus.py` (Lines 1–81 — entire file)
  - Constants: `_TEXT_SUFFIXES`, `_HEADING_RE`
  - Functions: `_extract_title`, `_split_chunks`, `load_chunks`
- **Mastery Outcomes:**
  1. Trace how `_split_chunks` prefers paragraph (`\n\n`) and sentence (`. `) boundaries over hard character cuts.
  2. Explain why `start = max(end - chunk_overlap, start + 1)` guarantees loop termination.
  3. Explain why `load_chunks` strips the first `# Heading` after extracting `title`.

---

## Section 2: Plain-English Mental Model & Business "Why"
`corpus.py` is the **librarian who slices thick policy binders into searchable index cards (`Chunk`)** — trying never to rip a sentence in half, and repeating a small overlap margin so ideas spanning two cards stay discoverable.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Sliding Window With Guaranteed Forward Progress:** `start = max(end - chunk_overlap, start + 1)` prevents infinite loops even if `chunk_overlap >= chunk_size`!
2. **Boundary-Aware Splitting:** Searches backwards (`rfind`) for `"\n\n"` then `". "` inside `[start, end)` before falling back to a hard cut at `end`.
3. **Deterministic File Walk:** `sorted(p for p in corpus_dir.rglob("*") ...)` ensures `chunk_id` ordering never varies across OS filesystems.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `ChallengeContract` (`corpus_dir`, `retrieval.chunk_size`, `retrieval.chunk_overlap`).
- **Outputs:** `list[Chunk]` with `chunk_id = f"{doc_id}::{index}"`.
- **Invariants:** Non-existent `corpus_dir` raises `FileNotFoundError`; only files matching `_TEXT_SUFFIXES = {".md", ".txt", ".html", ".csv", ".json", ".yaml", ".yml"}` are loaded.
- **Side Effects:** Read-only directory scan.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 13–18 (`_extract_title`):** Matches first Markdown `# Title`, else first non-empty line, else title-cased filename stem.
- **Lines 21–43 (`_split_chunks`):** Short-circuits empty text (`[]`) and text `<= chunk_size` (`[normalized]`); otherwise loops with paragraph/sentence boundary `rfind` and guaranteed-progress overlap advance.
- **Lines 46–81 (`load_chunks`):** Normalizes `\r\n` → `\n`, extracts title, removes first `# Heading`, **calls `collapse_whitespace(text)`**, computes relative `doc_id` and `source_path`, emits `Chunk` objects.

| Line(s) | Condition | Trigger | Exact Action |
| --- | --- | --- | --- |
| `23–26` | Empty or `<= chunk_size` | Short doc | Returns `[]` or `[normalized]` |
| `32–36` | `rfind("\n\n")` then `rfind(". ")` | Long doc | Snaps split to boundary if `> start` |
| `41–42` | `end >= len(normalized)` | Last chunk | Breaks loop cleanly |
| `50–51` | `not corpus_dir.exists()` | Bad path | Raises `FileNotFoundError` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `billing_refunds.md` (500 chars, `chunk_size=900`) → extracts `# Billing & Refunds` title → strips heading → 1 chunk `billing_refunds.md::0`.
- **Trace B (Failure Path):** Missing `corpus_dir` → line 51 raises `FileNotFoundError`.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Read-only; `errors="ignore"` safely skips invalid UTF-8 bytes.
- **Subtle bug note:** Calling `collapse_whitespace(text)` on line 63 **before** `_split_chunks` turns all `"\n\n"` into single spaces `" "`, making line 32 (`normalized.rfind("\n\n", start, end)`) dead code!

---

## Section 8: Rule, Math, or Prompt Anatomy
- `_HEADING_RE = re.compile(r"^#\s+(.*)$", re.MULTILINE)`: Matches level-1 Markdown heading anywhere at line start.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `contracts.{ChallengeContract, Chunk}` (`6.1`), `utils.{collapse_whitespace, project_root, resolve_path}` (`1.2`).
- **Forward Pointer:** Called by `pipeline.py` (`6.10`, `6.11`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Custom 23-line splitter vs LangChain `RecursiveCharacterTextSplitter` — zero heavy deps.
- **Brutally Honest Code Audit:**
  1. `corpus.py:63`: `collapse_whitespace(text)` destroys `"\n\n"` paragraph breaks *before* `_split_chunks` tries to split on `"\n\n"` (line 32)!
  2. `corpus.py:59`: `errors="ignore"` silently drops undecodable bytes.
- **3 MNC Interview Questions:**
  1. *Debugging:* **Why doesn't `_split_chunks` ever split on paragraph boundaries when called from `load_chunks`?** → Line 63 runs `collapse_whitespace(text)` first, flattening all newlines to spaces.
  2. *Correctness:* **How does line 43 prevent an infinite loop if `chunk_overlap >= chunk_size`?** → `max(end - chunk_overlap, start + 1)` forces `start` forward by at least 1 character every iteration.
  3. *Reproducibility:* **Why wrap `rglob("*")` in `sorted(...)`?** → Filesystem directory traversal order is non-deterministic across Linux/macOS/CI; sorting stabilizes `chunk_id`s.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Call `_split_chunks("a. b. c. d.", chunk_size=5, chunk_overlap=10)` and verify it terminates cleanly without hanging.
- **Rebuild-From-Scratch Target:** Fix the `collapse_whitespace` ordering in a scratch copy so `\n\n` splitting actually works.
- **Suggested Bonus Test:** Assert `_split_chunks` preserves paragraph splits when given multi-paragraph text.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why is `start = max(end - chunk_overlap, start + 1)` essential?
   <details><summary>Reveal Answer</summary>It guarantees forward progress even when `chunk_overlap >= chunk_size`, preventing an infinite loop.</details>
2. Which line turns `corpus.py:32`'s `\n\n` split into dead code?
   <details><summary>Reveal Answer</summary>Line 63 (`text = collapse_whitespace(text)`), which removes all newlines before calling `_split_chunks`.</details>
3. How is each `chunk_id` formatted?
   <details><summary>Reveal Answer</summary>`f"{doc_id}::{index}"` (line 74).</details>
4. Pitch `corpus.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`corpus.py` deterministically loads text/Markdown docs from `contract.corpus_dir`, extracts titles, splits long docs into overlapping sentence-aware `Chunk`s, and emits stable `doc_id::index` IDs for lexical retrieval.</details>

