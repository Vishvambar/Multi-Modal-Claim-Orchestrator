# Level 7.7 — Production Infra: `Dockerfile`, CI Workflow, ADR & Smoke Artifact

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 7.7 — Production Infra: Dockerfile, CI Workflow, ADR & Smoke Artifact`
- **Strict Prerequisites:** `Level 7.1`–`7.6`
- **Exact Source Scope:**
  - `Dockerfile` (Lines 1–24)
  - `.github/workflows/ci.yml` (Lines 1–40)
  - `docs/adr/001-completion-and-architecture-decisions.md` (Lines 1–47)
  - `docs/sample_smoke_output.json` (Lines 1–192)
- **Mastery Outcomes:**
  1. Explain every layer of the `Dockerfile` and why `ORCH_OFFLINE=true` + `python:3.12-slim` keeps builds lean and safe.
  2. Trace all 5 CI steps in `.github/workflows/ci.yml`.
  3. Explain why `docs/adr/001-*.md` and `docs/sample_smoke_output.json` make the repo interview-ready.

---

## Section 2: Plain-English Mental Model & Business "Why"
Great engineering isn't just working Python — it's **reproducible delivery**:
- `Dockerfile`: Packs the exact Python 3.12 runtime and dependencies into a clean offline-default container.
- `.github/workflows/ci.yml`: Automated bouncer running compile check, all 28 offline tests, and CLI demo on every push/PR to `main`.
- `docs/adr/001-*.md`: 1-page record of *why* key choices were made, what alternatives were rejected, and honest known limitations.
- `docs/sample_smoke_output.json`: Proof of a real offline end-to-end run including verified `audit_trail.jsonl` entries.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Docker Layer Caching:** Copying `pyproject.toml`, `README.md`, `src/`, and `code/requirements.txt` and running `pip install` *before* copying prompts/examples maximizes Docker layer reuse when only docs/configs change.
2. **Container Python Hygiene:** `PYTHONDONTWRITEBYTECODE=1` avoids `.pyc` clutter; `PYTHONUNBUFFERED=1` flushes progress logs immediately to `docker logs`.
3. **Architecture Decision Records (ADRs):** Lightweight immutable docs capturing **Context → Decisions → Rejected Alternatives → Known Limitations** for future engineers and interviewers.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Container default command:** `python -m claim_orchestrator run-claims --contract challenge/current/contract.toml --offline`.
- **CI triggers:** `push` and `pull_request` on `main`, `ubuntu-latest`, Python `3.12`, `ORCH_OFFLINE="true"`.
- **Smoke artifact:** Verified JSON with `mode`, `rows_processed=3`, `columns` (14), `offline_mode=true`, `provider_stats`, `sample_rows`, `audit_trail_entry_count=12`, `audit_trail_sample`.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **`Dockerfile` (Lines 1–24):** `python:3.12-slim`, env flags (`PYTHONDONTWRITEBYTECODE=1`, `PYTHONUNBUFFERED=1`, `ORCH_OFFLINE=true`), installs `code/requirements.txt` + `-e . --no-deps`, copies `configs/`, `challenge/current/contract.toml`, `examples/`, `code/main.py`, `code/evaluation/` (zero duplicate `code/src/` or `code/configs/`!).
- **`.github/workflows/ci.yml` (Lines 1–40):** Checkout (`v4`) → Python 3.12 with pip cache (`v5`) → Install deps & editable package → `compileall -q src code/main.py code/evaluation tests` → `unittest discover -s tests -p 'test_*.py' -v` → `demo --provider rule-based`.
- **`docs/adr/001-*.md` (Lines 1–47):** Documents 6 accepted decisions (offline-first provider, typed exceptions & retries, path/size safety, atomic persistence & audit trail, deterministic verify gate, lean stdlib footprint), 3 rejected alternatives, and 3 honest known limitations.
- **`docs/sample_smoke_output.json` (Lines 1–192):** Real output from 3 `sample_claims.csv` rows via `OfflineVisionProvider` showing `trace_id` correlation across `intake_validate`, `extract_context`, `vision_review`, and `verify_gate`.

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (CI Push):** Push to `main` → GitHub Actions spins `ubuntu-latest` → `ORCH_OFFLINE=true` → installs deps → `compileall` passes → 28/28 tests pass → demo succeeds.
- **Trace B (Docker Run):** `docker run --rm -v "$(pwd)/dataset:/app/dataset:ro" claim-orchestrator` → mounts dataset read-only → runs offline review safely.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Read-only dataset mount (`:ro`) prevents containers from mutating raw evidence.
- **Minor Docker gap:** `Dockerfile` runs as `root` (adding a non-root `USER` is a quick production hardening step).
- **CI gap:** `ruff` lint check is not yet enabled (would add instant style/import hygiene checks).

---

## Section 8: Rule, Math, or Prompt Anatomy
- `cache: pip` in `setup-python@v5` speeds CI runs by caching wheels across builds.

---

## Section 9: Dependency & Call-Graph Map
- Wraps and verifies the entire repo (`Tiers 1–7.6`). No code module imports these files.

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Single-stage `python:3.12-slim` vs multi-stage build — minimal deps install cleanly in seconds without C toolchains, keeping the Dockerfile crisp (24 lines).
- **Brutally Honest Code Audit:**
  1. `Dockerfile`: Runs as `root` rather than a non-root `appuser`.
  2. `Dockerfile`: Uses `pip install -e .` inside the container (works cleanly, though a regular non-editable install is also fine inside immutable images).
  3. `.github/workflows/ci.yml`: Runs `compileall` + `unittest` + `demo`, but does not yet run `ruff check .`.
- **3 MNC Interview Questions:**
  1. *Docker:* **Why copy `code/requirements.txt` and run `pip install` before copying `configs/` and `examples/`?** → Better Docker layer caching: editing a prompt won't trigger a full dependency reinstall.
  2. *CI/CD:* **Why force `ORCH_OFFLINE="true"` in CI?** → Guarantees zero flakiness, zero API cost, and zero secret exposure on pull requests (especially from forks).
  3. *Documentation:* **What belongs in a strong 1-page ADR?** → Context, concrete decisions made, realistic alternatives rejected *with reasons*, and honest known limitations.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Inspect `docs/sample_smoke_output.json` and trace one `trace_id` across all 4 stages (`intake_validate` → `extract_context` → `vision_review` → `verify_gate`).
- **Rebuild-From-Scratch Target:** Add a non-root `USER` + `ruff check` step to a scratch copy of `Dockerfile` and `ci.yml`.
- **Suggested Bonus Test:** Run `docker build -t claim-orchestrator .` locally if Docker is installed.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why is `PYTHONUNBUFFERED=1` set in `Dockerfile`?
   <details><summary>Reveal Answer</summary>So progress lines and structured JSON logs flush immediately to container stdout/stderr instead of sitting in Python's output buffer.</details>
2. Which 3 verification commands run in `.github/workflows/ci.yml`?
   <details><summary>Reveal Answer</summary>`python -m compileall -q ...`, `python -m unittest discover -s tests -p 'test_*.py' -v`, and `python -m claim_orchestrator demo --provider rule-based`.</details>
3. Name one rejected alternative documented in `docs/adr/001-*.md`.
   <details><summary>Reveal Answer</summary>Using an LLM for the verification gate, fabricating mock visual damage labels offline, or removing the legacy text-retrieval baseline.</details>
4. Pitch the production infra of `claim_orchestrator` in 30 seconds.
   <details><summary>Reveal Answer</summary>A lean `python:3.12-slim` offline-default `Dockerfile`, a GitHub Actions CI workflow running compile check + 28 offline tests + demo on every push/PR, a 1-page ADR recording real trade-offs and limitations, and a verified offline smoke artifact (`docs/sample_smoke_output.json`).</details>

