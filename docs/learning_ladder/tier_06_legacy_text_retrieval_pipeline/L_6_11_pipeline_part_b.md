# Level 6.11 — `pipeline.py` (Part B): Artifact Emission, Evaluation & `inspect_contract`

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.11 — pipeline.py (Part B): Artifact Emission, Evaluation & inspect_contract`
- **Strict Prerequisites:** `Level 6.10`
- **Exact Source Scope:** `src/claim_orchestrator/pipeline.py` (Lines 166–257)
  - End of `run_contract(...)`: CSV write/mirror, SHA-256 prompt hashes, `manifest.json`, `retrieved_evidence.jsonl`, `run_transcript.md`, `resolved_contract.toml`, `evaluation.json`, `RunSummary`
  - Function: `inspect_contract(contract_path, query)`
- **Mastery Outcomes:**
  1. List all 6 artifacts emitted by every `run_contract` execution.
  2. Trace how `inspect_contract` enables zero-LLM retrieval debugging before editing prompts.

---

## Section 2: Plain-English Mental Model & Business "Why"
Part B is the **shipping & debugging dock** of the legacy pipeline: it saves reproducible run bundles (`manifest.json` with SHA-256 hashes, `retrieved_evidence.jsonl`, `run_transcript.md`, `resolved_contract.toml`, optional `evaluation.json`) and exposes `inspect_contract()` so engineers can inspect BM25 search hits directly from the CLI.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
- **Retrieval-First Debugging (`inspect_contract`):** Always verify what BM25 retrieves *before* tuning prompts or swapping models — most RAG failures are retrieval failures, not LLM failures!
- **Immutable Run Manifests:** Recording `contract_hash` + `prompt_hashes` makes every output CSV auditable and reproducible.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Outputs:** `RunSummary` (`run_contract`) or `list[dict[str, object]]` with `rank`, `score`, `source_path`, `title`, `preview` (`inspect_contract`).
- **Side Effects:** Writes 5–6 files inside `artifacts/runs/<timestamp>-<slug>/` and mirrors `contract.output_csv` when configured.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 172–176:** Writes `output.csv` and mirrors to `contract.output_csv` if configured.
- **Lines 178–204:** Computes SHA-256 hashes for `system`, `solve`, `verify`, `contract.to_dict()`.
- **Lines 206–215:** Writes `manifest.json`, `retrieved_evidence.jsonl`, `run_transcript.md`, `resolved_contract.toml`.
- **Lines 217–234:** If `contract.expected_csv` exists, runs `evaluate_csv(...)` and writes `evaluation.json`; returns `RunSummary`.
- **Lines 237–257 (`inspect_contract`):** Loads contract + corpus, builds `LexicalIndex`, runs `index.search`, returns ranked previews (`hit.text[:240]`).

| Line(s) | Condition | Trigger | Exact Action |
| --- | --- | --- | --- |
| `173–176` | `if contract.output_csv` | Mirror path set | Copies `output.csv` to mirror |
| `179–187` | Prompt path non-empty | Configured prompts | Computes SHA-256 hash |
| `218–225` | `expected_path.exists()` | Demo run | Scores and writes `evaluation.json` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `inspect_contract("examples/demo_challenge/contract.toml", "charged twice")` → rank 1 hit is `billing_refunds.md`.
- **Trace B (External Contract):** `contract_path = "/tmp/c.toml"` → `_display_path` returns `"/tmp/c.toml"` without crashing `relative_to(root)`.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Uses `artifacts.write_json` / `write_jsonl` / `write_text` (all atomic!). `preview` truncates at 240 chars to keep CLI output crisp.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `preview = hit.text[:240]` keeps inspection readable in terminals without dumping huge chunks.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `artifacts`, `evaluation.evaluate_csv`, `utils.{sha256_file, sha256_text}`.
- **Forward Pointer:** `cli.py` (`7.1`), `test_demo_pipeline.py` & `test_retrieval.py` (`7.6`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Hashing `str(contract.to_dict())` instead of `stable_json(contract.to_dict())` (line 202) — works in Python, though `claim_review_pipeline.py`'s `stable_json` is cleaner and guaranteed canonical.
- **Brutally Honest Code Audit:** `pipeline.py:218` does not check `expected_path.resolve() == input_path.resolve()` (safe for `examples/demo_challenge/`, risky if someone reuses `expected_csv` on an unlabeled test file).
- **3 MNC Interview Questions:**
  1. *RAG Debugging:* **Why expose `inspect_contract()` as a standalone CLI command?** → Lets engineers separate retrieval bugs from prompt/LLM bugs in `<10 ms` at zero cost.
  2. *Reproducibility:* **What artifacts make a run fully auditable?** → `manifest.json` (hashes), `retrieved_evidence.jsonl`, `resolved_contract.toml`, and `run_transcript.md`.
  3. *Debugging:* **Why is `sha256_text(stable_json(...))` preferred over `sha256_text(str(...))`?** → `stable_json` guarantees deterministic key ordering across nested dicts regardless of insertion order.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m claim_orchestrator inspect --contract examples/demo_challenge/contract.toml --query "I forgot my password"`.
- **Rebuild-From-Scratch Target:** Switch line 202 in a scratch exercise to `stable_json`.
- **Suggested Bonus Test:** Verify `run_contract` works when passed a contract located in `/tmp/`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Which 4 files are always written to `run_dir` in addition to `output.csv`?
   <details><summary>Reveal Answer</summary>`manifest.json`, `retrieved_evidence.jsonl`, `run_transcript.md`, and `resolved_contract.toml`.</details>
2. How many characters does `inspect_contract` include in `preview`?
   <details><summary>Reveal Answer</summary>240 characters (`hit.text[:240]`, line 254).</details>
3. Why does `run_contract` use `_display_path` on lines 190, 198, and 229?
   <details><summary>Reveal Answer</summary>To prevent `ValueError` when the contract path lies outside `project_root()`.</details>
4. Pitch `pipeline.py` Part B in 30 seconds.
   <details><summary>Reveal Answer</summary>Part B emits reproducible hashed run artifacts, scores predictions against `expected_csv` via `evaluate_csv`, returns a uniform `RunSummary`, and provides `inspect_contract()` for instant zero-LLM retrieval debugging.</details>

