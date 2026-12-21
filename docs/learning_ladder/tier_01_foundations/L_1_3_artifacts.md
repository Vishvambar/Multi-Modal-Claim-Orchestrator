# Level 1.3 — `artifacts.py`: Atomic File Writes & Run Directories

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 1.3 — artifacts.py: Atomic File Writes & Run Directories`
- **Strict Prerequisites:** `Level 1.2` (`utils.py`: `ensure_directory`, `slugify`, `stable_json`)
- **Exact Source Scope:** `src/claim_orchestrator/artifacts.py` (Lines 1–108 — entire file)
  - Functions: `create_run_dir`, `write_text_atomic`, `write_csv_atomic`, `append_jsonl`, `write_json`, `write_jsonl`, `write_text`, `render_run_transcript`
- **Mastery Outcomes:**
  1. Explain why `tempfile.mkstemp(dir=path.parent)` + `flush()` + `os.fsync()` + `os.replace()` guarantees atomic crash-safe writes on POSIX filesystems.
  2. Trace how `create_run_dir` avoids colliding when two runs start in the same second.
  3. Differentiate when to use `write_jsonl` (atomic snapshot) versus `append_jsonl` (append-only audit trail).

---

## Section 2: Plain-English Mental Model & Business "Why"
Imagine saving a 44-row insurance claim report on a flaky laptop. If you overwrite `output.csv` directly and the power cuts out at row 20, you end up with a **half-written, corrupted CSV** — losing both your previous checkpoint and your current row.

`artifacts.py` behaves like a **draft-then-swap notary desk**:
- Write the complete new document onto a brand-new scratch sheet in the *same filing cabinet* (`dir=str(path.parent)`).
- Force the ink to dry on disk (`os.fsync`).
- Swap the scratch sheet over the old sheet in a single indivisible motion (`os.replace`).

**What breaks if `artifacts.py` uses plain `Path.write_text()`?**
A mid-write crash leaves a truncated `output.csv` or invalid `manifest.json`, breaking resume-on-restart and failing compliance audit checks.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **POSIX Atomic Rename (`os.replace(tmp_name, path)`):** On Linux/macOS, renaming a file *within the same filesystem* is atomic at the kernel level — readers see either the complete old file or the complete new file, never a half-written state.
2. **Why `dir=str(path.parent)` matters:** If the temp file lived in `/tmp` and `path` lived in `/home`, `os.replace` could raise `OSError: [Errno 18] Invalid cross-device link` (`EXDEV`). Creating the temp file next to the target guarantees the same mount point.
3. **`handle.flush()` vs `os.fsync(fd)`:** `flush()` pushes Python's userspace buffer into the OS kernel page cache; `os.fsync()` asks the kernel to flush dirty pages to physical storage.
4. **`os.fdopen(fd, ...)`:** Transfers ownership of the raw integer file descriptor returned by `tempfile.mkstemp()` to a Python context-managed file object so it is always closed properly.
5. **Collision-Free Directory Creation (`exist_ok=False`):** Even if two runs hit the exact same UTC second, `while candidate.exists():` appends `-01`, `-02`, and `mkdir(exist_ok=False)` fails loudly on race conditions instead of silently mixing two runs.

```python
# Minimal atomic write pattern (same directory + fsync + replace)
import os, tempfile
from pathlib import Path

def atomic_write(target: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=target.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, target)
```

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** Target `Path`, run name string, text/JSON/CSV rows/header, or transcript records.
- **Outputs:** Created run directory `Path` (`create_run_dir`), formatted Markdown string (`render_run_transcript`), or `None` for writers.
- **Business Invariants Enforced Here:**
  - Every full-file write (`write_text_atomic`, `write_csv_atomic`, `write_json`, `write_jsonl`, `write_text`) is atomic via temp-file + `fsync` + `os.replace`.
  - Temporary `.tmp` files are deleted inside `except Exception:` before re-raising.
  - `create_run_dir` never overwrites an existing run directory (`exist_ok=False`, line 23).
- **Side Effects / Disk Writes:** Creates directories and writes/appends files on disk.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 14–24
def create_run_dir(root: Path, name: str) -> Path:
    ensure_directory(root)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base_name = f"{stamp}-{slugify(name)}"
    candidate = root / base_name
    suffix = 1
    while candidate.exists():
        candidate = root / f"{base_name}-{suffix:02d}"
        suffix += 1
    candidate.mkdir(parents=True, exist_ok=False)
    return candidate
```
Creates a UTC-timestamped run folder under `root`, disambiguating same-second runs with `-01`, `-02`, etc.

```python
# Lines 27–44
def write_text_atomic(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
```
Same-directory temp file, UTF-8 write, `flush`, `fsync`, atomic `os.replace`, and deterministic cleanup on any failure.

```python
# Lines 47–65
def write_csv_atomic(
    path: Path, rows: Iterable[dict[str, str]], header: list[str]
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent),
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=header)
            writer.writeheader()
            writer.writerows(rows)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
```
Identical atomic pattern for CSVs, passing `newline=""` as required by Python's `csv.DictWriter` so line endings aren't doubled on Windows.

```python
# Lines 68–88
def append_jsonl(path: Path, record: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
        handle.write("\n")
        handle.flush()

def write_json(path: Path, data: object) -> None:
    write_text_atomic(path, stable_json(data))

def write_jsonl(path: Path, rows: Iterable[dict[str, object]]) -> None:
    lines = [
        json.dumps(row, ensure_ascii=False, sort_keys=True) for row in rows
    ]
    write_text_atomic(path, ("\n".join(lines) + "\n") if lines else "")

def write_text(path: Path, content: str) -> None:
    write_text_atomic(path, content)
```
`append_jsonl` opens in append mode (`"a"`) and flushes each JSON line immediately for the live audit trail; `write_json`, `write_jsonl`, and `write_text` all delegate to `write_text_atomic`.

```python
# Lines 91–108
def render_run_transcript(contract_name: str, records: list[dict[str, object]]) -> str:
    lines = [f"# Run Transcript — {contract_name}", ""]
    for record in records:
        lines.append(f"## Row {record['row_number']} — {record['row_id']}")
        lines.append("")
        lines.append(f"- Query: {record['query']}")
        lines.append(f"- Status: {record['status']}")
        lines.append(f"- Product Area: {record['product_area']}")
        lines.append(f"- Request Type: {record['request_type']}")
        lines.append(f"- Top Sources: {', '.join(record['top_sources']) or 'none'}")
        reasons = record.get("reasons", [])
        if reasons:
            lines.append(f"- Escalation Reasons: {', '.join(reasons)}")
        lines.append(f"- Response: {record['response']}")
        lines.append(f"- Justification: {record['justification']}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"
```
Renders a human-readable Markdown run transcript for the **legacy text-retrieval pipeline** (`pipeline.py`).

### Branch & Exception Matrix
| Line(s) | Condition / Exception | Trigger Input | Exact Action / Return |
| --- | --- | --- | --- |
| `20–22` | `candidate.exists()` | Two runs in same UTC second | Appends `-01`, `-02`, ... until unused |
| `40–43` | `except Exception:` | Disk full / non-UTF-8 / write error | Unlinks `tmp_name` if present, re-raises |
| `62–65` | `except Exception:` | Dict row has extra key not in `header` (`ValueError`) | Unlinks `tmp_name` if present, re-raises |
| `84` | `if lines else ""` | Empty `rows` iterable | Writes `""` instead of stray `"\n"` |
| `102–103` | `if reasons:` | Escalated legacy row | Adds `- Escalation Reasons:` bullet |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (`write_csv_atomic` for 1 Claim Row)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `50` | `path.parent.mkdir(parents=True, exist_ok=True)` | Parent directory exists | Safe even for new output paths |
| 2 | `51–55` | `tempfile.mkstemp(dir=..., prefix=".output.csv.", suffix=".tmp")` | Hidden temp file created on same FS | Avoids cross-device `EXDEV` |
| 3 | `57–61` | `writer.writeheader(); writer.writerows(rows); flush(); fsync()` | Complete CSV persisted to disk | Protects against power loss |
| 4 | `61` | `os.replace(tmp_name, path)` | `output.csv` atomically points to new file | Zero torn-read window |

### Trace B — Failure Path (`write_csv_atomic` with Unknown Column Key)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `51–55` | `tempfile.mkstemp(...)` | Temp file created | Ready to write |
| 2 | `59` | `writer.writerows([{"bad_col": "x"}])` | Raises `ValueError: dict contains fields not in fieldnames` | Strict `DictWriter` default (`extrasaction="raise"`) |
| 3 | `62–65` | `os.unlink(tmp_name); raise` | Temp file deleted; original `output.csv` untouched; exception propagated | Zero partial corruption, zero junk files |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash (`SIGKILL`):**
  - During `write_text_atomic` / `write_csv_atomic`: original file stays 100% intact; only an orphan `.tmp` file remains (git-ignored by `*.tmp`).
  - During `append_jsonl`: prior JSONL lines are flushed; only the last in-flight line could be truncated.
- **Resource / Latency Profile:** `os.fsync()` adds ~1–5 ms per call on SSD (negligible for 44 rows; would matter at 10,000+ rows/sec).
- **Security & Privacy Surface:** `mkstemp()` creates temp files with restrictive mode `0600` (owner-only), which `os.replace` preserves! That is safer than world-readable temp files.

---

## Section 8: Rule, Math, or Prompt Anatomy
- **Naming pattern:** `f"{stamp}-{slugify(name)}"` (`YYYYMMDD-HHMMSS-<slug>`) sorts lexicographically in chronological order.
- **Suffix padding:** `f"{base_name}-{suffix:02d}"` keeps up to 99 same-second collisions cleanly sorted.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `utils.{ensure_directory, slugify, stable_json}` (`Level 1.2`).
- **Forward Pointer Only:** Imported by `observability.py` (`1.4`), `claim_review_pipeline.py` (`5.1`–`5.5`), and `pipeline.py` (`6.10`–`6.11`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Atomic CSV/JSONL files vs SQLite — zero schema migrations, human-inspectable with `cat`/`head`, trivial Git/CI diffing; *rejected* SQLite because this pipeline is single-process batch execution, not multi-writer OLTP.
- **Brutally Honest Code Audit:**
  1. `artifacts.py:14-24`: `create_run_dir` has a tiny TOCTOU race between `while candidate.exists():` and `mkdir(exist_ok=False)` if two processes start simultaneously in the exact same second (it will crash cleanly with `FileExistsError` rather than corrupting data).
  2. `artifacts.py:68-73`: `append_jsonl` calls `flush()` but not `os.fsync()` (intentional for speed, weaker than atomic writers on hard power loss).
  3. `artifacts.py:27-65`: `write_text_atomic` and `write_csv_atomic` duplicate the temp-file boilerplate — could be a small shared context manager, kept flat for clarity.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why must `mkstemp` use `dir=str(path.parent)`?** → `os.replace` is atomic only within the same filesystem; crossing mount points (like `/tmp` → `/home`) fails with `EXDEV`.
  2. *Debugging:* **What happens to `output.csv` permissions after `os.replace` from `mkstemp`?** → `mkstemp` creates `0600` files, so the replaced `output.csv` becomes owner-only — good for security, surprising if a different user/group needs read access in a shared container.
  3. *Systems:* **What's the difference between `flush()` and `os.fsync()`?** → `flush()` copies Python userspace buffers to OS RAM cache; `os.fsync()` forces the OS to persist those bytes to disk blocks.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Pass a row containing an unexpected key `"oops": "1"` to `write_csv_atomic` against an existing CSV and verify: (a) `ValueError` is raised, (b) the old CSV is unchanged, and (c) no `.tmp` file remains.
- **Rebuild-From-Scratch Target:** Write `write_text_atomic(path, content)` from scratch in 15 lines including cleanup on exception.
- **Suggested Bonus Test:** Assert `create_run_dir` creates `<stamp>-demo-01` when called twice within the same second.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why is `os.replace` inside the same directory safer than `path.write_text`?
   <details><summary>Reveal Answer</summary>It guarantees atomic swap at the kernel level so readers never observe a half-written or truncated file on crash.</details>
2. What does `write_jsonl(path, [])` write to disk?
   <details><summary>Reveal Answer</summary>An empty string `""` (0 bytes), because line 84 uses `("\n".join(lines) + "\n") if lines else ""`.</details>
3. What exception does `create_run_dir` raise if two processes race on the same directory name?
   <details><summary>Reveal Answer</summary>`FileExistsError`, because line 23 calls `mkdir(parents=True, exist_ok=False)`.</details>
4. Pitch `artifacts.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`artifacts.py` is the persistence layer that gives `claim_orchestrator` crash-safe atomic writes (`mkstemp` + `fsync` + `os.replace`) for CSV/JSON/Markdown outputs, append-only JSONL flushing for audit trails, and collision-resistant UTC run directories.</details>

