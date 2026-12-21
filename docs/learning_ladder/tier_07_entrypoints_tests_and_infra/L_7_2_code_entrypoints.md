# Level 7.2 — Standalone `code/` Entrypoints & Single-Source Verification

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 7.2 — Standalone code/ Entrypoints & Single-Source Verification`
- **Strict Prerequisites:** `Level 5.5`, `Level 7.1`
- **Exact Source Scope:**
  - `code/main.py` (Lines 1–236)
  - `code/evaluation/main.py` (Lines 1–79)
  - `code/evaluation/experiment_loop.py` (Lines 1–119)
  - Verified absence of `code/src/` and `code/configs/` (deleted in commit `ef4846f`)
- **Mastery Outcomes:**
  1. Explain how `code/main.py` auto-discovers `dataset/` and generates a temporary TOML contract pointing to root-relative paths.
  2. Explain how `code/evaluation/main.py` reuses `_default_contract_text` while swapping `input_csv = expected_csv`.
  3. Explain why `experiment_loop.py` is dry-run by default and requires `--execute` to spend model quota.

---

## Section 2: Plain-English Mental Model & Business "Why"
Previously, `code/` held duplicate copies of `src/` and `configs/` (a classic drift trap — `code/configs/prompts/` fell out of sync!). After commit `ef4846f`, `code/src/` and `code/configs/` are **gone** — `code/main.py`, `code/evaluation/main.py`, and `code/evaluation/experiment_loop.py` are now thin convenience runners importing straight from the installed `claim_orchestrator` package and root `configs/prompts/`.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Dynamic Temp Contract Generation (`tempfile.mkdtemp`):** Generates a valid TOML contract pointing to whichever dataset file exists (`claims.csv` or `test.csv`, `sample_claims.csv` or `sample.csv`) without editing repo files.
2. **Quota-Safe Dry-Run Pattern (`--execute`):** `experiment_loop.py` prints the exact experiment matrix and `estimated_successful_calls` first, refusing to spend tokens unless `--execute` is explicitly supplied.
3. **Scoped Env Mutation (`try ... finally`):** `_run_variant` restores every overridden env var (`ORCH_USE_FEW_SHOT`, `ORCH_IMAGE_DETAIL`) in `finally:` so variants never bleed into each other.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- `code/main.py`: CLI flags `--contract`, `--max-rows`, `--output` (default `"output.csv"`), `--offline`, `--structured-logs`.
- `code/evaluation/main.py`: CLI flags `--max-rows`, `--output` (default `"code/evaluation/sample_predictions.csv"`), `--offline`, `--structured-logs`.
- `code/evaluation/experiment_loop.py`: CLI flags `--variants`, `--max-rows` (default `3`), `--execute`.
- **Single-source contract:** Zero duplicate `code/src/` or `code/configs/` directories exist on disk.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **`code/main.py`:** `_find_dataset_dir()` probes `../dataset`, `code/dataset`, `../challenge/current/dataset`; `_pick_existing()` picks first existing CSV; `_default_contract_text()` builds root-relative TOML (NO `../` prefix since `ef4846f`!); `main()` runs `run_claim_review`.
- **`code/evaluation/main.py`:** `_sample_contract_text()` clones `_default_contract_text` and replaces `input_csv =` with `expected_csv`'s literal so `run_claim_review` automatically triggers `evaluation.json`!
- **`code/evaluation/experiment_loop.py`:** Defines 4 `VARIANTS` (`baseline`, `few_shot`, `high_detail`, `few_shot_high_detail`), prints plan JSON, exits early unless `--execute`, runs each variant restoring `os.environ` in `finally:`.

| File & Line(s) | Condition | Trigger | Exact Action |
| --- | --- | --- | --- |
| `code/main.py:21-25` | No candidate dir exists | Missing dataset | Raises `FileNotFoundError` |
| `code/main.py:194-203` | `--contract` omitted | Default run | Generates temp TOML in `/tmp/orchestrate_contract_*` |
| `code/evaluation/main.py:29-33` | Line starts with `input_csv = ` | Sample run | Replaces with `sample_claims.csv` path literal |
| `code/evaluation/experiment_loop.py:86-98` | Unknown variant / no `--execute` | Dry run | Raises `SystemExit` or prints plan & returns |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `code/main.py --offline --max-rows 2 --output /tmp/out.csv` → imports installed `claim_orchestrator` → generates root-relative TOML → processes 2 rows offline → prints `RunSummary` JSON.
- **Trace B (Quota Guard):** `code/evaluation/experiment_loop.py --max-rows 2` → prints `estimated_successful_calls: 6` and `"Dry run only."` with 0 API calls.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Temp contract dirs created by `tempfile.mkdtemp` are not deleted afterward (tiny 3 KB TOML files in `/tmp`). `experiment_loop.py` restores `os.environ` cleanly even on exception.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `estimated_successful_calls = len(selected) * (args.max_rows or 20)` gives transparent cost visibility before spending quota.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `claim_orchestrator.claim_review_pipeline.run_claim_review` (`5.5`), `claim_orchestrator.utils.stable_json` (`1.2`).
- **Forward Pointer:** `Dockerfile` copies `code/main.py` and `code/evaluation/`; CI runs `compileall` over them.

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Keeping `code/main.py` as a thin wrapper preserves existing README commands while eliminating duplicate code maintenance.
- **Brutally Honest Code Audit:**
  1. `code/main.py:200`: `tempfile.mkdtemp()` leaves temp contract directories behind in `/tmp/` after exit.
  2. `code/evaluation/experiment_loop.py:44`: Uses `os.environ.setdefault("ORCH_RESUME_OUTPUT", "false")` without restoring it in `finally:`!
- **3 MNC Interview Questions:**
  1. *Architecture:* **Why did deleting `code/src/` and `code/configs/` prevent a real bug?** → Previously `code/configs/prompts/` drifted out of sync with root `configs/prompts/`, causing `code/main.py` to silently run older prompts without injection defense!
  2. *Cost Control:* **How does `experiment_loop.py` protect free-tier quota?** → Requires explicit `--execute` and prints estimated call counts in dry-run mode.
  3. *Debugging:* **What had to change in `code/main.py` when removing `code/src/`?** → Relative dataset paths in `_default_contract_text()` had to drop the `../` prefix because `project_root()` switched from `code/` to the repo root.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python code/evaluation/experiment_loop.py --variants bogus` and watch `SystemExit: Unknown variants: bogus`.
- **Rebuild-From-Scratch Target:** Wrap `code/main.py`'s `mkdtemp` inside `tempfile.TemporaryDirectory()` so temp contracts auto-clean on exit.
- **Suggested Bonus Test:** Verify `code/evaluation/experiment_loop.py --max-rows 2` exits `0` with `"execute": false`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. What happens if you run `code/evaluation/experiment_loop.py` without `--execute`?
   <details><summary>Reveal Answer</summary>It prints the JSON experiment plan and `estimated_successful_calls`, then returns without calling any model.</details>
2. Why were the `../` prefixes removed from `_default_contract_text` in `code/main.py`?
   <details><summary>Reveal Answer</summary>After deleting `code/src/`, `project_root()` resolved to the repository root instead of `code/`.</details>
3. How does `code/evaluation/main.py` make `run_claim_review` emit `evaluation.json`?
   <details><summary>Reveal Answer</summary>It replaces `input_csv =` with `expected_csv`'s literal (`sample_claims.csv`), satisfying `expected_path.resolve() == input_path.resolve()`.</details>
4. Pitch the `code/` entrypoints in 30 seconds.
   <details><summary>Reveal Answer</summary>They are thin single-source runners importing the installed `claim_orchestrator` package directly: `code/main.py` runs claims with auto-discovered datasets, `code/evaluation/main.py` scores labeled samples, and `experiment_loop.py` provides dry-run-first prompt ablations.</details>

