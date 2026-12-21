# Level 7.1 — `__main__.py` & `cli.py`: The `hko` Console Interface

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 7.1 — __main__.py & cli.py: The hko Console Interface`
- **Strict Prerequisites:** `Level 5.5`, `Level 5.6`, `Level 6.9`, `Level 6.11`
- **Exact Source Scope:**
  - `src/claim_orchestrator/__main__.py` (Lines 1–4)
  - `src/claim_orchestrator/cli.py` (Lines 1–160)
    - Functions: `_build_parser`, `_handle_kickoff`, `main`
    - Subcommands: `demo`, `run`, `run-claims`, `inspect`, `evaluate`, `evaluate-claims`, `kickoff`
- **Mastery Outcomes:**
  1. Trace both `python -m claim_orchestrator ...` and `hko ...` into `cli.main()`.
  2. Distinguish `offline=True if args.offline else None` from `offline=args.offline` (preserving `.env` fallback!).

---

## Section 2: Plain-English Mental Model & Business "Why"
`cli.py` is the **switchboard** exposing every capability of both pipelines as clean, scriptable terminal subcommands that always print parseable JSON (`stable_json(...)`) to `stdout`.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
- **Tri-State Flag Pattern (`True if args.offline else None`):** When `--offline` is omitted, passing `None` lets `run_claim_review` consult `ORCH_OFFLINE` in `.env` — passing `False` would accidentally override `.env`!
- **`add_subparsers(dest="command", required=True)`:** Gives strict subcommand dispatch and helpful `--help` output per command using stdlib `argparse`.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- Prints formatted JSON (`stable_json(asdict(summary))` or report dict) to `stdout`; structured logs (when `--structured-logs` is passed) go to `stderr`.
- `kickoff` creates a dated Markdown note under `artifacts/notes/`.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **`__main__.py` (Lines 1–4):** Calls `main()` under `if __name__ == "__main__":`.
- **`cli.py` (Lines 15–82):** `_build_parser()` declares 7 subcommands (`demo`, `run`, `run-claims` with `--offline`/`--structured-logs`, `inspect`, `evaluate`, `evaluate-claims` with `--set-columns`/`--identity-columns`, `kickoff`).
- **`cli.py` (Lines 85–160):** `_handle_kickoff(name)` writes template note; `main()` dispatches every subcommand cleanly.

| Subcommand | Target Function | Key Flags | Output |
| --- | --- | --- | --- |
| `demo` | `run_contract("examples/demo_challenge/contract.toml")` | `--provider`, `--model` | `RunSummary` JSON |
| `run` | `run_contract` | `--contract`, `--provider`, `--model`, `--max-rows` | `RunSummary` JSON |
| `run-claims` | `run_claim_review` | `--contract`, `--max-rows`, `--offline`, `--structured-logs` | `RunSummary` JSON |
| `inspect` | `inspect_contract` | `--contract`, `--query` | Ranked hits JSON |
| `evaluate` | `evaluate_csv` | `--expected`, `--predicted`, `--id-column` | Metrics JSON |
| `evaluate-claims` | `evaluate_claim_review_csv` | `--expected`, `--predicted`, `--set-columns`, `--identity-columns` | Set-aware metrics JSON |
| `kickoff` | `_handle_kickoff` | `--name` | Relative note path |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `python -m claim_orchestrator run-claims --contract challenge/current/contract.toml --offline --structured-logs` → passes `offline=True, structured_logs=True` → prints JSON `RunSummary` to `stdout`, JSON logs to `stderr`.
- **Trace B (Failure Path):** `python -m claim_orchestrator unknown` → `argparse` prints usage error and exits with status `2`.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Thin wrapper delegating to tested pipeline modules. `kickoff` uses `name` directly in filename (local developer utility).

---

## Section 8: Rule, Math, or Prompt Anatomy
- Default `--set-columns`: `"risk_flags,supporting_image_ids"`.
- Default `--identity-columns`: `"user_id,image_paths,user_claim,claim_object"`.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `claim_review_pipeline.run_claim_review` (`5.5`), `multimodal_evaluation.evaluate_claim_review_csv` (`5.6`), `evaluation.evaluate_csv` (`6.9`), `pipeline.{inspect_contract, run_contract}` (`6.11`), `utils` (`1.2`).
- **Forward Pointer:** Invoked by `Dockerfile`, `.github/workflows/ci.yml`, and `test_claim_review_integration.py` (`7.5`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Stdlib `argparse` vs `click`/`typer` — zero dependency bloat.
- **Brutally Honest Code Audit:**
  1. `cli.py:17`: Description still says `"HackerRank Orchestrate starter CLI"`.
  2. `cli.py:89`: `_handle_kickoff` interpolates `name` without `slugify(name)`.
- **3 MNC Interview Questions:**
  1. *CLI Design:* **Why pass `offline=True if args.offline else None` instead of `offline=args.offline`?** → Preserves env-var precedence: omitting `--offline` lets `ORCH_OFFLINE=true` in `.env` take effect.
  2. *Piping:* **Why separate `stdout` JSON summary from `stderr` structured logs?** → Allows downstream tools (`jq`, CI scripts) to parse `stdout` cleanly even when verbose logs are enabled.
  3. *Packaging:* **How does `hko` differ from `python -m claim_orchestrator`?** → Both invoke `claim_orchestrator.cli:main`; `hko` runs via `pyproject.toml`'s `[project.scripts]` shim while `-m` invokes `__main__.py`.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/hko run-claims --help` and confirm `--offline` and `--structured-logs` appear.
- **Rebuild-From-Scratch Target:** Add a `--dry-run` option sketch for `kickoff` in a scratch copy.
- **Suggested Bonus Test:** Assert `hko` console script exits `0` on `evaluate-claims --help`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why is `offline=True if args.offline else None` better than `offline=args.offline`?
   <details><summary>Reveal Answer</summary>When `--offline` is not passed, `None` allows `run_claim_review` to read `ORCH_OFFLINE` from the environment / `.env` file.</details>
2. Which 7 subcommands exist in `cli.py`?
   <details><summary>Reveal Answer</summary>`demo`, `run`, `run-claims`, `inspect`, `evaluate`, `evaluate-claims`, `kickoff`.</details>
3. Where does `hko` point in `pyproject.toml`?
   <details><summary>Reveal Answer</summary>`claim_orchestrator.cli:main`.</details>
4. Pitch `cli.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`cli.py` is the zero-dependency `argparse` switchboard for both pipelines, exposing 7 JSON-outputting subcommands with tri-state `--offline` precedence and clean `stderr` structured logging.</details>

