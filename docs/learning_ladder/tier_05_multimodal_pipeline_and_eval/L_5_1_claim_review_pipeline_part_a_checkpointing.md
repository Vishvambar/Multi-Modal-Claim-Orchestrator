# Level 5.1 — Claim Review Pipeline (Part A): Checkpointing & Safe Resume

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 5.1 — Claim Review Pipeline (Part A): Checkpointing & Safe Resume`
- **Strict Prerequisites:** `Level 1.3` (`artifacts.py`), `Level 1.4` (`observability.py`), `Level 1.5` (`claim_review_config.py`)
- **Exact Source Scope:** `src/claim_orchestrator/claim_review_pipeline.py` (Lines 1–150)
  - Constant: `OBJECT_PARTS_BY_OBJECT` (`car`: 12, `laptop`: 10, `package`: 8 including `unknown`)
  - Functions: `_read_input_rows`, `_write_output_csv`, `_load_resume_rows`
- **Mastery Outcomes:**
  1. Trace how `_load_resume_rows` validates identity columns row-by-row before trusting a checkpointed `output.csv`.
  2. Explain why corrupt checkpoint files emit a structured `WARNING` log instead of crashing or silently failing.
  3. Explain why `OBJECT_PARTS_BY_OBJECT` restricts parts strictly per `claim_object`.

---

## Section 2: Plain-English Mental Model & Business "Why"
A 44-row live run with rate-limit delays takes ~20 minutes. If your laptop sleeps at row 30, you must **not** re-pay tokens for rows 1–30 — AND you must **not** accidentally stitch row 1–30 from *yesterday's* dataset onto row 31–44 of *today's* dataset!

`_load_resume_rows` acts like a **bookmark with a fingerprint check**:
- If `output.csv` exists and `ORCH_RESUME_OUTPUT` is enabled, verify the header contains all 14 required columns.
- Compare each existing row's identity columns (`user_id`, `image_paths`, `user_claim`, `claim_object`) against `input_rows[index]`.
- Stop resuming at the **first mismatch** (`break`) so corrupted or reordered checkpoints never pollute new runs.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Prefix-Only Idempotent Resume:** `for index, existing in enumerate(existing_rows[: len(input_rows)]):` stops at the first identity mismatch, preserving only the contiguous verified prefix.
2. **Typed Error Logging Over Bare `except Exception:`:** Catching `(OSError, csv.Error, UnicodeDecodeError)` specifically lets programming bugs (`TypeError`, `NameError`) surface loudly while gracefully restarting from scratch on corrupt checkpoint files.
3. **Per-Object Schema Scoping:** `"screen"` is valid for `laptop`, NOT for `car` — `OBJECT_PARTS_BY_OBJECT` enforces cross-field domain validity.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `path: Path`, `input_rows`, `header`, `identity_columns`, optional `logger: StructuredLogger | None`.
- **Outputs:** `list[dict[str, str]]` (0..`len(input_rows)` verified rows) or `[]` to restart fresh.
- **Business Invariants Enforced Here:**
  - Resumed rows always match `header` exactly (`{column: existing.get(column, "") for column in header}`).
  - Resumed prefix always matches `input_rows[:k]` on every column in `identity_columns`.
  - `_write_output_csv` delegates strictly to atomic `write_csv_atomic`.
- **Side Effects / Disk Writes:** `_write_output_csv` atomically replaces `path`; `_load_resume_rows` is read-only (+ optional `WARNING` JSON log).

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 49–88
OBJECT_PARTS_BY_OBJECT = {
    "car": {"front_bumper", "rear_bumper", "door", "hood", "windshield",
            "side_mirror", "headlight", "taillight", "fender", "quarter_panel",
            "body", "unknown"},
    "laptop": {"screen", "keyboard", "trackpad", "hinge", "lid", "corner",
               "port", "base", "body", "unknown"},
    "package": {"box", "package_corner", "package_side", "seal", "label",
                "contents", "item", "unknown"},
}
```
Maps each of the 3 `claim_object` categories to its legal `object_part` set.

```python
# Lines 91–150
def _read_input_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))

def _write_output_csv(path: Path, rows: list[dict[str, str]], header: list[str]) -> None:
    write_csv_atomic(path, rows, header)

def _load_resume_rows(*, path: Path, input_rows: list[dict[str, str]],
                      header: list[str], identity_columns: list[str],
                      logger: StructuredLogger | None = None) -> list[dict[str, str]]:
    if not path.exists() or os.getenv("ORCH_RESUME_OUTPUT", "true").lower() not in {"1", "true", "yes"}:
        return []
    try:
        existing_rows = _read_input_rows(path)
    except (OSError, csv.Error, UnicodeDecodeError) as exc:
        if logger is not None:
            logger.emit(level="WARNING", event="resume_load_failed",
                        stage="intake_validate", outcome="restarting_fresh",
                        detail=f"Could not read existing checkpoint {path.name}: {exc}")
        return []
    if not existing_rows:
        return []
    if any(column not in existing_rows[0] for column in header):
        if logger is not None:
            logger.emit(level="WARNING", event="resume_header_mismatch",
                        stage="intake_validate", outcome="restarting_fresh",
                        detail=f"Existing checkpoint {path.name} is missing required columns.")
        return []

    resume_rows: list[dict[str, str]] = []
    for index, existing in enumerate(existing_rows[: len(input_rows)]):
        expected_input = input_rows[index]
        identity_matches = all(
            existing.get(column, "") == expected_input.get(column, "")
            for column in identity_columns
        )
        if not identity_matches:
            break
        resume_rows.append({column: existing.get(column, "") for column in header})
    return resume_rows
```

### Branch & Exception Matrix
| Line(s) | Condition / Exception | Trigger Input | Exact Action / Return |
| --- | --- | --- | --- |
| `108–113` | File missing or `ORCH_RESUME_OUTPUT=false` | Fresh run | Returns `[]` |
| `116–125` | `OSError` / `csv.Error` / `UnicodeDecodeError` | Corrupt UTF-8 checkpoint | Logs `WARNING` `resume_load_failed`, returns `[]` |
| `126–127` | `not existing_rows` | Header-only CSV | Returns `[]` |
| `128–137` | Missing required header column | Legacy schema CSV | Logs `WARNING` `resume_header_mismatch`, returns `[]` |
| `146–147` | `not identity_matches` | Row order changed | `break`s, keeps verified prefix only |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Resume 20 of 44 Rows)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `108` | `path.exists()` & `ORCH_RESUME_OUTPUT="true"` | Proceeds | Resume enabled |
| 2 | `115` | `_read_input_rows(path)` | 20 dicts | Valid CSV |
| 3 | `128` | Header check | All 14 present | Schema compatible |
| 4 | `140–149` | Identity loop `0..19` | All 20 match | Returns 20 rows; pipeline starts at row 21 |

### Trace B — Failure Path (Corrupt Byte in Checkpoint)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `115` | `_read_input_rows(corrupt_path)` | Raises `UnicodeDecodeError` | Non-UTF-8 bytes |
| 2 | `116–125` | Caught & logged `WARNING` | Returns `[]` | Safe fresh restart with audit signal |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** `_write_output_csv` is atomic, so a crash never leaves a torn checkpoint file.
- **Resource / Latency Profile:** O(R) read for R rows (instant for 44–10,000 rows).
- **Security & Privacy Surface:** `logger.emit` logs only `path.name` (filename), not full host paths or claim contents.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `ORCH_RESUME_OUTPUT` accepts `{"1", "true", "yes"}` (note: omits `"on"`, unlike `vision_failover._env_truthy`).

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `artifacts.write_csv_atomic` (`1.3`), `observability.StructuredLogger` (`1.4`).
- **Forward Pointer Only:** Called by `run_claim_review` (`5.5`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Contiguous prefix matching vs dict-by-`user_id` matching — simpler and preserves exact CSV ordering; *rejected* dict-keying by `user_id` because one user could theoretically submit two different claims!
- **Brutally Honest Code Audit:**
  1. `claim_review_pipeline.py:108`: `os.getenv("ORCH_RESUME_OUTPUT", "true").lower()` lacks `.strip()` and `"on"` (unlike `vision_failover._env_truthy`).
  2. `claim_review_pipeline.py:128`: Checks `any(col not in existing_rows[0] ...)`, which catches missing columns but ignores **extra** stray columns (stripped cleanly at line 148).
  3. `claim_review_pipeline.py:49-88`: `OBJECT_PARTS_BY_OBJECT` duplicates the part names listed in `contract.toml`.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why match resume rows by all 4 `identity_columns` instead of just `user_id`?** → A single user can submit multiple claims; matching `(user_id, image_paths, user_claim, claim_object)` guarantees row-level idempotency without silent collisions.
  2. *Debugging:* **What happens if a run fails after row 20 and you pass `--max-rows 10`?** → Line 140 slices `existing_rows[:len(input_rows)]`, returning only the first 10 verified rows and making 0 new API calls.
  3. *Reliability:* **Why narrow `except Exception:` to `(OSError, csv.Error, UnicodeDecodeError)`?** → Prevents swallowing real programming bugs (`KeyError`, `AttributeError`) while handling expected I/O corruption gracefully.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Write a 1-row CSV with `user_id="WRONG"` as the checkpoint and run `_load_resume_rows` — confirm it breaks at index 0 and returns `[]`.
- **Rebuild-From-Scratch Target:** Rewrite `_load_resume_rows` using `identity_columns` prefix checking in 25 lines.
- **Suggested Bonus Test:** Verify `_load_resume_rows` stops at row 2 when rows 0–1 match and row 2 has a different `user_claim`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why does `_load_resume_rows` check `existing_rows[: len(input_rows)]`?
   <details><summary>Reveal Answer</summary>So running with a smaller `--max-rows` never returns more checkpointed rows than requested input rows.</details>
2. Which 3 exception types are caught when reading a checkpoint CSV?
   <details><summary>Reveal Answer</summary>`OSError`, `csv.Error`, and `UnicodeDecodeError` (line 116).</details>
3. What does `_load_resume_rows` do if row 3's `claim_object` disagrees with `input_rows[3]`?
   <details><summary>Reveal Answer</summary>It executes `break` (line 147) and returns only rows 0–2.</details>
4. Pitch Part A in 30 seconds.
   <details><summary>Reveal Answer</summary>Part A defines per-object valid part sets and implements crash-safe atomic CSV checkpointing with prefix-verified idempotent resume and structured warning logs on corrupt/mismatched checkpoints.</details>

