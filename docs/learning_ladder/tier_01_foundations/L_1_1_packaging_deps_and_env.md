# Level 1.1 — Packaging, Dependencies & Environment Contract

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 1.1 — Packaging, Dependencies & Environment Contract`
- **Strict Prerequisites:** `None — Absolute Starting Point`
- **Exact Source Scope:**
  - `pyproject.toml` (Lines 1–22): `[build-system]`, `[project]`, `[project.optional-dependencies]`, `[project.scripts]`, `[tool.setuptools.packages.find]`
  - `code/requirements.txt` (Lines 1–4): `openai`, `groq`, `pillow`, `pillow-avif-plugin`
  - `.env.example` (Lines 1–42): Root offline/live execution flags, cost assumptions, multimodal vision keys, legacy text-pipeline keys
  - `code/.env.example` (Lines 1–33): Multimodal-only env var template
  - `.gitignore` (Lines 1–39): Secret, cache, artifact, and OS junk exclusions
- **Mastery Outcomes:**
  1. Explain why `pip install -e . --no-deps` is required for `claim_orchestrator` imports and the `hko` console script.
  2. Trace which runtime dependencies are needed in offline mode vs live mode and why `code/requirements.txt` was missing `groq`.
  3. Defend the `.env.example` + `.gitignore` secret-hygiene contract and explain every `ORCH_*` runtime knob.

---

## Section 2: Plain-English Mental Model & Business "Why"
Think of these five files as the **building permits, electrical panel diagram, and locked key cabinet** of an insurance claims office. Before a single claim photo is inspected, the system needs to know:
- Where the Python package lives on disk (`src/` layout in `pyproject.toml`).
- Which third-party tools must be installed (`openai`, `groq`, `pillow`, `pillow-avif-plugin`).
- Which switches toggle safe offline mode (`ORCH_OFFLINE=true`) versus paid/free live APIs.
- Which sensitive files (`.env`, local SQLite/temp caches, generated run dumps) must **never** enter Git history.

**What breaks if these files are wrong or missing?**
- A stale editable install (which actually happened in this repo after renaming `hackerrank_orchestrator` → `claim_orchestrator`) causes `ModuleNotFoundError: No module named 'claim_orchestrator'` across tests and entrypoints.
- Omitting `groq` from `code/requirements.txt` causes `GroqVisionProvider` to fail at runtime in fresh Docker/CI builds even when `GROQ_API_KEY` is set.
- Leaving `.env` out of `.gitignore` risks leaking live API keys (`GROQ_API_KEY`, `GEMINI_API_KEY`, `GITHUB_TOKEN`, `OPENROUTER_API_KEY`) to public GitHub repositories.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **`src/` Package Layout (`pyproject.toml`):** Putting code under `src/claim_orchestrator/` instead of `./claim_orchestrator/` prevents Python from accidentally importing the un-installed local folder instead of the installed package. That guarantees tests exercise the exact same package consumers install.
2. **Editable Install (`pip install -e .`):** Instead of copying `.py` files into `site-packages/`, Python writes a tiny `.pth` / finder hook pointing back to `src/`. Edits to `src/claim_orchestrator/*.py` take effect immediately — *unless* you rename the package directory without re-running `pip install -e .`.
3. **Console Script Entrypoints (`[project.scripts]`):** `hko = "claim_orchestrator.cli:main"` tells `pip` to generate an executable shim `venv/bin/hko` that imports `claim_orchestrator.cli` and calls `main()`.
4. **Fail-Safe Default Env Values:** Setting `ORCH_OFFLINE=true` in `.env.example` guarantees a newcomer cloning the repo does not accidentally burn API quota or crash on missing credentials.
5. **`.gitignore` Negation Rules (`!`):** Ignoring `artifacts/runs/*` while un-ignoring `!artifacts/runs/.gitkeep` preserves the empty directory skeleton in Git without tracking bulky run logs.

```python
# How setuptools discovers packages under src/
# Matches [tool.setuptools.packages.find] where = ["src"]
from pathlib import Path
assert (Path("src") / "claim_orchestrator" / "__init__.py").exists()
```

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** Developer environment variables, `pip` build tool, Git working tree.
- **Outputs:** Installed editable package `claim-orchestrator-starter==0.1.0`, `hko` CLI binary, clean env template for offline/live runs.
- **Business Invariants Enforced Here:**
  - Zero hard dependencies in `pyproject.toml` (`dependencies = []`, line 11) for the stdlib-first legacy core.
  - `requires-python = ">=3.12"` (line 10) guarantees native `tomllib`, `X | Y` union types, and `Path.is_relative_to()`.
  - `.env` is always git-ignored (`.gitignore`, line 3).
  - `ORCH_OFFLINE=true` is the default in both `.env.example` files.
- **Side Effects / Disk Writes:** None at runtime; `pip install -e .` writes metadata into `venv/lib/python*/site-packages/`.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

### `pyproject.toml` (Lines 1–22)
```toml
# Lines 1–3
[build-system]
requires = ["setuptools>=69"]
build-backend = "setuptools.build_meta"
```
Declares PEP 517 build backend using `setuptools>=69`.

```toml
# Lines 5–16
[project]
name = "claim-orchestrator-starter"
version = "0.1.0"
description = "Hackathon-ready starter for HackerRank Orchestrate"
readme = "README.md"
requires-python = ">=3.12"
dependencies = []

[project.optional-dependencies]
openai = ["openai>=1.93.0"]
anthropic = ["anthropic>=0.57.0"]
dev = ["pytest>=8.4.0", "ruff>=0.12.0"]
```
Zero core runtime deps keep the legacy baseline stdlib-only. Optional extras group SDKs for live APIs and dev tools.

```toml
# Lines 18–22
[project.scripts]
hko = "claim_orchestrator.cli:main"

[tool.setuptools.packages.find]
where = ["src"]
```
Registers the `hko` CLI shim and restricts package discovery to `src/`.

### `code/requirements.txt` (Lines 1–4)
```text
# Lines 1–4
openai>=1.93.0
groq>=0.15.0
pillow>=10.0.0
pillow-avif-plugin>=1.4.0
```
Runtime packages for the multimodal pipeline (`openai` for GitHub Models & OpenRouter, `groq` for Llama/Qwen vision, `pillow` + `pillow-avif-plugin` for image conversion/resizing). Gemini uses stdlib `urllib.request`, so no Google SDK is needed.

### `.env.example` (Lines 1–42) & `code/.env.example` (Lines 1–33)
- Lines 5–16: Execution switches (`ORCH_OFFLINE=true`, `ORCH_RESUME_OUTPUT=true`, `ORCH_ROW_DELAY_SECONDS=5`, `ORCH_VISION_COOLDOWN_SECONDS=15`, `ORCH_VISION_MAX_CYCLES=2`, `ORCH_IMAGE_DETAIL=auto`, `ORCH_USE_FEW_SHOT=false`, `ORCH_PROVIDER_ORDER=groq_llama,gemini,github_models,openrouter,groq_qwen`) and cost assumptions (`ORCH_ASSUMED_INPUT_USD_PER_M=2.50`, `ORCH_ASSUMED_OUTPUT_USD_PER_M=10.00`).
- Lines 19–32: Vision provider keys and model overrides (`GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_QWEN_MODEL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GITHUB_TOKEN`, `GITHUB_MODEL`, `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `OPENROUTER_HTTP_REFERER`, `OPENROUTER_TITLE`).
- Root `.env.example` lines 35–42 additionally document legacy text-pipeline vars (`ORCH_PROVIDER`, `ORCH_MODEL`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `ANTHROPIC_API_KEY`, `OPENAI_COMPAT_*`).

### `.gitignore` (Lines 1–39)
- Lines 1–13: Python virtualenvs, `.env`, bytecode, test/lint caches, build artifacts, `*.egg-info/`.
- Lines 14–25: Run outputs, notes, challenge artifacts with `.gitkeep` negations.
- Lines 27–39: Added ignores for `/log.txt`, `/output.csv`, `/dataset/output.csv`, `/code.zip`, `.DS_Store`, `Thumbs.db`, `*.tmp`, `*.bak`, `*.db`, `*.sqlite*`, `.orchestrate_image_cache/`, `/code/artifacts/runs/`.

### Branch & Exception Matrix
| Line(s) | Condition / Rule | Trigger Input | Exact Action / Outcome |
| --- | --- | --- | --- |
| `pyproject.toml:10` | `requires-python = ">=3.12"` | Python 3.10 installer | `pip` rejects installation cleanly |
| `pyproject.toml:11` | `dependencies = []` | `pip install -e . --no-deps` | Installs package with zero external wheels |
| `.gitignore:3` | `.env` | `git add .` with `.env` present | File ignored; never staged |
| `.gitignore:15-16` | `artifacts/runs/*` + `!artifacts/runs/.gitkeep` | New run folder created | Run files ignored; `.gitkeep` stays tracked |
| `.gitignore:34-37` | `*.tmp`, `*.bak`, `*.db`, `*.sqlite*` | Atomic write crash leaves `.tmp` | Never accidentally committed |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Fresh Developer Setup, Offline Mode)
| Step | Line(s) | Action | Resulting State | Why |
| --- | --- | --- | --- | --- |
| 1 | `code/requirements.txt:1-4` | `pip install -r code/requirements.txt` | `openai`, `groq`, `pillow`, `pillow-avif-plugin` installed | Multimodal SDKs + image libs ready |
| 2 | `pyproject.toml:18-22` | `pip install -e . --no-deps` | `claim_orchestrator` importable & `venv/bin/hko` created | Editable install binds `src/` |
| 3 | `.env.example:5` | `cp .env.example .env` | `ORCH_OFFLINE=true` active | Safe zero-key default |
| 4 | `.gitignore:3` | `git status` | `.env` is invisible to Git | Prevents accidental secret commit |

### Trace B — Failure / Adversarial Path (Stale Rename Without Reinstall)
| Step | Line(s) | Action | Resulting State | Why |
| --- | --- | --- | --- | --- |
| 1 | `pyproject.toml:6` | Repo renamed from `hackerrank_orchestrator` → `claim_orchestrator` | Old editable `.pth` still points to deleted folder | `pip` metadata was not refreshed |
| 2 | `venv/bin/python -m unittest` | Test imports `from claim_orchestrator.pipeline import ...` | `ModuleNotFoundError: No module named 'claim_orchestrator'` | Finder cannot locate renamed package |
| 3 | Fix | `pip install -e . --no-deps` | Editable finder updated to current `src/` | All 28 tests import cleanly |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** `pip install` failures leave no partial repo mutations. Atomic `.tmp` leftovers are git-ignored by `.gitignore:34`.
- **Resource / Latency Profile:** Zero runtime overhead. `pip install -e .` takes ~2 seconds with cached build dependencies.
- **Security & Privacy Surface:** `.env` is ignored, `.env.example` holds zero real secrets, and `Thumbs.db` / `*.bak` / `*.sqlite*` are excluded. **Residual gap:** `.gitignore` ignores `.env` by exact name at any depth, but does not explicitly ignore `.env.local` or `.env.production` (if someone creates those).

---

## Section 8: Rule, Math, or Prompt Anatomy
- `requires-python = ">=3.12"`: Required for stdlib `tomllib` (3.11+) and modern typing syntax.
- `ORCH_ASSUMED_INPUT_USD_PER_M=2.50` / `ORCH_ASSUMED_OUTPUT_USD_PER_M=10.00`: Conservative GPT-4o-class pricing used purely for cost estimation in `evaluation_report.md` (free-tier actual cash cost can be `$0.00`).

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** None (Level 1.1 is the root of the ladder).
- **Forward Pointer Only:** Used by every module (`1.2`–`7.7`), `Dockerfile`, and `.github/workflows/ci.yml`.

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off (Chosen vs. Rejected):** Keeping `dependencies = []` in `pyproject.toml` and vision deps in `code/requirements.txt` avoids forcing heavy installs for the legacy demo — *rejected* bundling `groq`/`openai`/`pillow` as mandatory core deps.
- **Brutally Honest Code Audit:**
  1. `pyproject.toml:8` still says `"Hackathon-ready starter for HackerRank Orchestrate"` (stale description after portfolio rename).
  2. `pyproject.toml:13-16` omits a `vision` optional extra (`groq`, `openai`, `pillow`, `pillow-avif-plugin`), splitting dependency truth across `pyproject.toml` and `code/requirements.txt`.
  3. `.gitignore:19-22` still contains ignored rules for deleted `submissions/*` and `challenge/archive/*` (harmless, minor clutter).
  4. `code/.env.example` duplicates a subset of root `.env.example` — two files to update when adding new `ORCH_*` knobs.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why use a `src/` layout over a flat root package?** → Prevents importing the raw working tree by accident during tests, ensuring tests verify the installed distribution layout and console scripts.
  2. *Debugging:* **After renaming a package, why did `python -m unittest` fail while `PYTHONPATH=src python -m unittest` passed?** → The editable install metadata in `site-packages/` still pointed to the old folder path; re-running `pip install -e . --no-deps` regenerated the editable finder.
  3. *Security:* **How do you guarantee new contributors don't commit secrets or burn API quota on first run?** → Commit `.env.example` with empty keys and `ORCH_OFFLINE=true`, ignore `.env` in `.gitignore`, and enforce secret scanning in pre-commit/CI.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Temporarily comment out `groq>=0.15.0` mentally or check `pip show claim-orchestrator-starter`. Run:
  `./venv/bin/python -c "import claim_orchestrator; print(claim_orchestrator.__file__)"`
  Verify it prints `.../src/claim_orchestrator/__init__.py` (NOT `code/src/`).
- **Rebuild-From-Scratch Target:** Rewrite a minimal `pyproject.toml` (20 lines) with `src/` discovery, Python 3.12 constraint, `vision` optional extra, and `hko` script entrypoint without looking.
- **Suggested Bonus Test:** Add a CI step verifying `git ls-files | grep -E '(^\.env$|/\.env$)'` returns empty.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why is `ORCH_OFFLINE=true` the right default in `.env.example`?
   <details><summary>Reveal Answer</summary>It guarantees safe, zero-cost, reproducible local execution and prevents accidental quota exhaustion or crashes when API keys are absent.</details>
2. Why does `code/requirements.txt` NOT list a Google Gemini SDK?
   <details><summary>Reveal Answer</summary>`GeminiVisionProvider` calls the Gemini REST endpoint directly via stdlib `urllib.request`, so zero extra package is required.</details>
3. What caused `ModuleNotFoundError: No module named 'claim_orchestrator'` earlier in this repo?
   <details><summary>Reveal Answer</summary>The package was renamed from `hackerrank_orchestrator` to `claim_orchestrator` without re-running `pip install -e .`, leaving a stale editable install pointing to a non-existent folder.</details>
4. In 30 seconds, explain how `pyproject.toml`, `code/requirements.txt`, and `.env.example` fit together.
   <details><summary>Reveal Answer</summary>`pyproject.toml` defines the stdlib-first `src/claim_orchestrator` package and `hko` CLI; `code/requirements.txt` adds the multimodal SDKs (`openai`, `groq`) and image processors (`pillow`, `pillow-avif-plugin`); `.env.example` documents every offline/live switch with safe defaults while `.gitignore` blocks real `.env` secrets.</details>

