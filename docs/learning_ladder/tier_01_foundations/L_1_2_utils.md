# Level 1.2 — `utils.py`: Paths, Hashing, Env Loading & Secret Redaction

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 1.2 — utils.py: Paths, Hashing, Env Loading & Secret Redaction`
- **Strict Prerequisites:** `Level 1.1`
- **Exact Source Scope:** `src/claim_orchestrator/utils.py` (Lines 1–85 — entire file)
  - Constants: `_PROJECT_ROOT`, `_SENTENCE_SPLIT_RE`
  - Functions: `project_root`, `resolve_path`, `ensure_directory`, `load_env_file`, `slugify`, `iso_utc_now`, `sha256_text`, `sha256_file`, `stable_json`, `collapse_whitespace`, `split_sentences`, `redact_secrets`
- **Mastery Outcomes:**
  1. Trace how `_PROJECT_ROOT` resolves identically whether invoked from repo root, `code/main.py`, or `pytest`/`unittest`.
  2. Explain why `load_env_file` uses `os.environ.setdefault()` instead of direct assignment.
  3. Explain the exact regex boundaries of `redact_secrets()` and spot what secret formats it misses.

---

## Section 2: Plain-English Mental Model & Business "Why"
`utils.py` is the **Swiss Army knife** shared by every single layer above it. It has **zero internal imports** — it depends only on Python's standard library. Think of it as the warehouse's label printer, padlock, stopwatch, and paper shredder:
- `project_root()` / `resolve_path()` compute reliable absolute paths no matter what working directory a cron job or Docker container uses.
- `sha256_text()` / `sha256_file()` produce tamper-evident fingerprints of contracts and prompt templates so every run's `manifest.json` proves *exact* reproducibility.
- `load_env_file()` pulls local secrets from `.env` without clobbering CI/container overrides.
- `redact_secrets()` scrubs API keys/tokens before anything touches logs or audit trails.

**What breaks if `utils.py` is buggy?**
- Wrong `_PROJECT_ROOT` breaks prompt loading, contract resolution, and artifact paths across the entire system.
- Overwriting `os.environ` inside `load_env_file()` would silently override explicit `ORCH_OFFLINE=true` passed in Docker/CI.
- Weak `redact_secrets()` risks leaking live credentials into `audit_trail.jsonl` or stderr JSON logs.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **`Path(__file__).resolve().parents[2]`:** `resolve()` follows symlinks and returns an absolute canonical path. For `src/claim_orchestrator/utils.py`:
   - `parents[0]` = `src/claim_orchestrator/`
   - `parents[1]` = `src/`
   - `parents[2]` = repo root!
2. **`os.environ.setdefault(key, value)`:** Sets `key` only if it is **not already defined** in the process environment. Real env vars (CI, Docker `-e`, shell prefix) always win over `.env`.
3. **Chunked SHA-256 (`iter(lambda: handle.read(65536), b"")`):** Reads files in 64 KB chunks so hashing a large file uses constant O(1) memory instead of loading the entire file into RAM.
4. **Regex Lookbehind (`(?<=[.!?])\s+`):** Splits text on whitespace *immediately after* sentence-ending punctuation without consuming the punctuation itself.
5. **Canonical JSON (`sort_keys=True, ensure_ascii=False`):** Guarantees identical Python dicts always serialize to byte-identical strings — essential so `sha256_text(stable_json(config))` is deterministic across runs.

```python
# Chunked hashing in constant memory (64 KB buffer)
import hashlib
from pathlib import Path
def digest(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
```

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** Paths/strings, arbitrary JSON-serializable objects, raw `.env` file text.
- **Outputs:** Resolved `Path`, lowercase slug strings, ISO-8601 UTC timestamps, 64-char hex SHA-256 digests, canonical JSON strings, redacted strings.
- **Business Invariants Enforced Here:**
  - `project_root()` is immutable for the lifetime of the process (computed once at import time, line 11).
  - `slugify()` never returns an empty string (falls back to `"run"`, line 47).
  - `iso_utc_now()` always uses UTC timezone (`timezone.utc`, line 51).
  - `load_env_file()` never crashes if `.env` is missing (returns early, lines 33–34).
- **Side Effects / Disk Writes:** Only `ensure_directory()` creates folders on disk (`mkdir(parents=True, exist_ok=True)`). `load_env_file()` mutates `os.environ` via `setdefault`. All other functions are pure.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 11–28
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

def project_root() -> Path:
    return _PROJECT_ROOT

def resolve_path(path_like: str | Path, base: Path | None = None) -> Path:
    path = Path(path_like)
    if path.is_absolute():
        return path
    return (base or project_root()) / path

def ensure_directory(path: str | Path) -> Path:
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory
```
Computes `_PROJECT_ROOT` once, leaves absolute paths untouched in `resolve_path`, and creates nested directories idempotently.

```python
# Lines 31–42
def load_env_file(path: str | Path) -> None:
    env_path = Path(path)
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)
```
Lightweight zero-dependency `.env` loader (no `python-dotenv` needed). Uses `split("=", 1)` so values containing `=` (like base64 tokens or query strings) are preserved intact.

```python
# Lines 45–85
def slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return cleaned or "run"

def iso_utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()

def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()

def stable_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)

def collapse_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()

def split_sentences(text: str) -> list[str]:
    normalized = collapse_whitespace(text)
    if not normalized:
        return []
    return [sentence.strip() for sentence in _SENTENCE_SPLIT_RE.split(normalized) if sentence.strip()]

def redact_secrets(text: str) -> str:
    text = re.sub(r"(?i)(api[_-]?key\s*[=:]\s*)(\S+)", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)(token\s*[=:]\s*)(\S+)", r"\1[REDACTED]", text)
    return text
```
Provides deterministic slugging, UTC timestamps, SHA-256 digests, canonical JSON, whitespace/sentence utilities, and basic secret scrubbing.

### Branch & Exception Matrix
| Line(s) | Condition | Trigger Input | Exact Action / Return |
| --- | --- | --- | --- |
| `19–21` | `path.is_absolute()` | `"/tmp/c.toml"` | Returns `Path("/tmp/c.toml")` directly |
| `22` | Relative path | `"configs/prompts/..."` | Returns `(base or _PROJECT_ROOT) / path` |
| `33–34` | `not env_path.exists()` | Missing `.env` | Returns `None` silently |
| `37–38` | Empty / `#` comment / no `=` | `"# comment"` | Skips line via `continue` |
| `47` | `cleaned` empty | `"!!!"` | Returns fallback `"run"` |
| `76–77` | `not normalized` | `"   \n  "` | Returns `[]` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (`load_env_file` + `sha256_text` + `redact_secrets`)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `39–41` | `'ORCH_MODEL="gpt-4o"'.split("=", 1)` | `key='ORCH_MODEL', value='gpt-4o'` | Strips outer quotes safely |
| 2 | `42` | `os.environ.setdefault("ORCH_MODEL", "gpt-4o")` | Kept if already set, else assigned | Respects CI/shell overrides |
| 3 | `66` | `stable_json({"b": 1, "a": 2})` | `'{\n  "a": 2,\n  "b": 1\n}'` | Deterministic key ordering |
| 4 | `83` | `redact_secrets("api_key=abc123")` | `"api_key=[REDACTED]"` | Matches case-insensitive `api_key=` |

### Trace B — Failure / Adversarial Path (Edge Cases in `redact_secrets` & `resolve_path`)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `83–84` | `redact_secrets("Authorization: Bearer eyJ...")` | **UNCHANGED** (leaked!) | Regex only matches `api_key`/`token`, not `Bearer ` |
| 2 | `83–84` | `redact_secrets("GITHUB_TOKEN=ghp_abc")` | `"GITHUB_TOKEN=[REDACTED]"` | Matches `token=` inside `GITHUB_TOKEN=` |
| 3 | `19–22` | `resolve_path("../../etc/passwd")` | Returns `<root>/../../etc/passwd` | `resolve_path` is NOT a sandboxed resolver (that lives in `image_utils.py`) |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** `utils.py` performs no multi-step writes; `mkdir` is idempotent.
- **Resource / Latency Profile:** `sha256_file` streams in 64 KB chunks (O(1) RAM). All regexes are linear-time (no catastrophic backtracking).
- **Security & Privacy Surface:**
  - `resolve_path` does **not** enforce directory containment — callers handling untrusted user paths (like `image_paths`) **must** use `image_utils.resolve_safe_image_path()`.
  - `redact_secrets()` misses `Bearer <jwt>`, `secret=...`, `password=...`, and query-string `?key=<gemini_key>` in Gemini URLs (`vision_failover.py`).

---

## Section 8: Rule, Math, or Prompt Anatomy
- `_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")`: Splits cleanly on sentence endings while keeping punctuation intact.
- `redact_secrets` pattern `r"(?i)(api[_-]?key\s*[=:]\s*)(\S+)"`: Captures the label in group 1 and replaces the non-whitespace value (group 2) with `[REDACTED]`.
- `load_env_file` chunk `.strip().strip('"').strip("'")`: Note that chaining `.strip('"').strip("'")` strips *both* if a value starts with `"` and ends with `'` (harmless for standard env files, worth knowing).

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** None (pure Python stdlib).
- **Forward Pointer Only:** Imported by almost every module in Tiers 1–7 (`artifacts.py`, `observability.py`, `claim_review_config.py`, `multimodal_helpers.py`, `multimodal_evaluation.py`, `claim_review_pipeline.py`, `contracts.py`, `corpus.py`, `rules.py`, `prompts.py`, `llm.py`, `evaluation.py`, `pipeline.py`, `cli.py`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Custom 12-line `load_env_file()` vs `python-dotenv` — keeps zero core dependencies and works out of the box everywhere, at the cost of not supporting `export FOO=bar` or multiline env values.
- **Brutally Honest Code Audit:**
  1. `utils.py:82-85`: `redact_secrets()` misses `?key=<GEMINI_API_KEY>` query parameters, `Authorization: Bearer ...`, and standalone key prefixes (`gsk_`, `ghp_`, `AIza`).
  2. `utils.py:41`: `value.strip().strip('"').strip("'")` does not strip inline comments (`KEY=val # comment`).
  3. `utils.py:11`: `_PROJECT_ROOT = Path(__file__).resolve().parents[2]` assumes editable/source layout; if installed as a non-editable wheel into `site-packages/`, `parents[2]` would point to `site-packages`'s parent instead of the working directory!
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why does `load_env_file` use `setdefault`?** → Twelve-Factor App precedence: explicit process environment variables (Kubernetes/Docker/CI) must always override local `.env` files.
  2. *Debugging:* **What happens if `claim_orchestrator` is installed as a normal (non-editable) wheel?** → `_PROJECT_ROOT` resolves to `venv/lib/python3.12/`, breaking relative lookups for `configs/prompts/` unless overridden or loaded via `importlib.resources`.
  3. *Security:* **How would you harden `redact_secrets()` for Gemini REST calls?** → Add patterns for `([?&]key=)[^&\s]+`, `(?i)(bearer\s+)\S+`, and `(?i)(secret|password)\s*[=:]\s*\S+`.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -c "from claim_orchestrator.utils import redact_secrets; print(redact_secrets('GET /v1?key=AIzaSyTEST123'))"`. Observe that the key is **not** redacted.
- **Rebuild-From-Scratch Target:** Rewrite `load_env_file` + `sha256_file` + `stable_json` (30 lines) handling comments, quotes, and `=` inside values.
- **Suggested Bonus Test:** Add unit tests for `load_env_file` precedence (existing env var not overwritten) and `slugify("!!!")` returning `"run"`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why is `iter(lambda: handle.read(65536), b"")` preferred over `handle.read()` in `sha256_file()`?
   <details><summary>Reveal Answer</summary>It streams the file in 64 KB chunks so memory usage stays constant O(1) regardless of file size.</details>
2. What does `resolve_path("/abs/path.toml", Path("/repo"))` return?
   <details><summary>Reveal Answer</summary>`Path("/abs/path.toml")` — line 20 returns absolute paths directly without joining `base`.</details>
3. Name one secret format that `redact_secrets()` currently fails to scrub.
   <details><summary>Reveal Answer</summary>`Authorization: Bearer <token>`, `?key=<GEMINI_API_KEY>` query parameters, or `password=...`.</details>
4. Pitch `utils.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`utils.py` is the zero-dependency stdlib foundation providing root-relative path resolution, Twelve-Factor `.env` loading, chunked SHA-256 hashing for reproducible manifests, canonical sorted JSON serialization, UTC timestamps, and regex-based secret redaction.</details>

