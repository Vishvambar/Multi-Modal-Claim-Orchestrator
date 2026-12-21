# Level 1.4 — `observability.py`: Structured JSON Logging & Append-Only Audit Trail

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 1.4 — observability.py: Structured JSON Logging & Append-Only Audit Trail`
- **Strict Prerequisites:** `Level 1.2` (`utils.py`: `iso_utc_now`, `redact_secrets`), `Level 1.3` (`artifacts.py`: `append_jsonl`)
- **Exact Source Scope:** `src/claim_orchestrator/observability.py` (Lines 1–122 — entire file)
  - Function: `new_trace_id`
  - Dataclass: `AuditEntry` (+ `to_dict`)
  - Classes: `AuditTrail` (`__init__`, `record`, `entries`), `StructuredLogger` (`__init__`, `emit`)
- **Mastery Outcomes:**
  1. Trace how a single 16-hex `trace_id` correlates every stage of a claim row across `audit_trail.jsonl` and stderr JSON logs.
  2. Explain why `AuditTrail.record()` flushes each event immediately to JSONL instead of waiting until the end of the run.
  3. Explain why `detail` is redacted both on `AuditTrail.record()` and in `AuditEntry.to_dict()`.

---

## Section 2: Plain-English Mental Model & Business "Why"
In insurance claims, *"the AI rejected my claim"* is never an acceptable answer. Regulators, QA engineers, and customers need a **flight data recorder (black box)** showing every step the system took:
- Did intake accept or block the image path?
- Which history risk flags fired?
- Which vision provider answered, did it fail over, and how many milliseconds did it take?
- Did the deterministic verification gate override any hallucinated image ID or enum?

`observability.py` provides two clean instruments:
- `AuditTrail`: An **append-only ledger** (`audit_trail.jsonl`) recording every stage transition per claim row.
- `StructuredLogger`: A **machine-parseable JSON log emitter** (stderr or injected stream) for real-time monitoring without polluting stdout JSON summaries.

**What breaks if `observability.py` is removed?**
You lose explainability, latency attribution, fallback visibility, and post-mortem forensics when a 44-row run hits rate limits or rejects a suspicious photo.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Correlation ID (`trace_id`):** `uuid.uuid4().hex[:16]` generates a 64-bit random hex identifier per claim row. Every stage (`intake_validate`, `extract_context`, `vision_review`, `verify_gate`, `checkpoint_persist`) stamps the same `trace_id`, so `grep <trace_id> audit_trail.jsonl` reconstructs the full lifecycle of one claim.
2. **Defense-in-Depth Redaction:** Calling `redact_secrets()` when storing `detail` AND when serializing `to_dict()` ensures secrets never leak even if someone constructs an `AuditEntry` directly.
3. **`@dataclass(slots=True)`:** Removes per-instance `__dict__` overhead, reduces RAM per entry, and prevents typos like `entry.outcom = "ok"`.
4. **Defensive Copy on `@property entries`:** Returning `list(self._entries)` stops callers from mutating `trail._entries` in place (preserving append-only semantics in memory too).
5. **Structured Logging to `stderr`:** CLI commands print final JSON summaries to `stdout`. Writing JSON log lines to `stderr` keeps `stdout` cleanly pipeable into `jq`!

```python
# Correlating a single claim across JSONL audit entries
import json
events = [json.loads(line) for line in open("audit_trail.jsonl")]
row_events = [e for e in events if e["trace_id"] == "99af63253c3448ee"]
```

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `trace_id`, `row_key`, `stage`, `outcome`, optional `rule_triggered`, `provider`, `fallback_used`, `escalated`, `latency_ms`, `detail`.
- **Outputs:**
  - `new_trace_id()` → 16-char lowercase hex `str`.
  - `AuditTrail.record(...)` → `AuditEntry` (also appended as JSON line to `self.path`).
  - `StructuredLogger.emit(...)` → `dict[str, Any]` (also written to `self._stream` when `enabled=True`).
- **Business Invariants Enforced Here:**
  - Every `AuditEntry` carries an ISO-8601 UTC timestamp.
  - `latency_ms` is rounded to 2 decimal places.
  - `level` in `StructuredLogger.emit` is normalized to uppercase.
  - `detail` is always passed through `redact_secrets()`.
- **Side Effects / Disk Writes:** `AuditTrail.record()` appends one line to `audit_trail.jsonl` immediately. `StructuredLogger.emit()` writes one JSON line to `self._stream` (default `sys.stderr`) and flushes.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 14–36
def new_trace_id() -> str:
    return uuid.uuid4().hex[:16]


@dataclass(slots=True)
class AuditEntry:
    trace_id: str
    row_key: str
    stage: str
    outcome: str
    timestamp_utc: str = field(default_factory=iso_utc_now)
    rule_triggered: str = ""
    provider: str = ""
    fallback_used: bool = False
    escalated: bool = False
    latency_ms: float = 0.0
    detail: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["detail"] = redact_secrets(str(data["detail"]))
        return data
```
Defines the immutable-style slotted audit record schema and its redacted dictionary serializer.

```python
# Lines 39–79
class AuditTrail:
    """Append-only JSONL decision/audit trail for explainable claim runs."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._entries: list[AuditEntry] = []

    def record(
        self,
        *,
        trace_id: str,
        row_key: str,
        stage: str,
        outcome: str,
        rule_triggered: str = "",
        provider: str = "",
        fallback_used: bool = False,
        escalated: bool = False,
        latency_ms: float = 0.0,
        detail: str = "",
    ) -> AuditEntry:
        entry = AuditEntry(
            trace_id=trace_id,
            row_key=row_key,
            stage=stage,
            outcome=outcome,
            rule_triggered=rule_triggered,
            provider=provider,
            fallback_used=fallback_used,
            escalated=escalated,
            latency_ms=round(latency_ms, 2),
            detail=redact_secrets(detail),
        )
        self._entries.append(entry)
        append_jsonl(self.path, entry.to_dict())
        return entry

    @property
    def entries(self) -> list[AuditEntry]:
        return list(self._entries)
```
Appends every event immediately to `audit_trail.jsonl` and stores a copy in `self._entries`. Keyword-only arguments (`*`) prevent positional mix-ups between `row_key`, `stage`, and `outcome`!

```python
# Lines 82–122
class StructuredLogger:
    """Single-line JSON logger with secret redaction and trace correlation."""

    def __init__(self, stream: TextIO | None = None, *, enabled: bool = True) -> None:
        self._stream = stream if stream is not None else sys.stderr
        self._enabled = enabled

    def emit(
        self,
        *,
        level: str = "INFO",
        event: str,
        trace_id: str = "",
        stage: str = "",
        row_key: str = "",
        provider: str = "",
        fallback_used: bool = False,
        outcome: str = "",
        latency_ms: float | None = None,
        detail: str = "",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "timestamp_utc": iso_utc_now(),
            "level": level.upper(),
            "event": event,
            "trace_id": trace_id,
            "stage": stage,
            "row_key": row_key,
            "provider": provider,
            "fallback_used": fallback_used,
            "outcome": outcome,
        }
        if latency_ms is not None:
            payload["latency_ms"] = round(latency_ms, 2)
        if detail:
            payload["detail"] = redact_secrets(detail)
        if self._enabled:
            self._stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            self._stream.write("\n")
            self._stream.flush()
        return payload
```
Returns the structured payload dict unconditionally (handy for unit tests!) and writes to `self._stream` only when `enabled=True`.

### Branch & Exception Matrix
| Line(s) | Condition | Trigger Input | Exact Action / Return |
| --- | --- | --- | --- |
| `86` | `stream is not None else sys.stderr` | Default init | Writes JSON logs to `stderr`, keeping `stdout` clean |
| `114–115` | `latency_ms is not None` | `latency_ms=12.345` | Adds `"latency_ms": 12.35` to payload |
| `116–117` | `if detail:` | Non-empty detail string | Adds redacted `"detail"` key |
| `118–121` | `if self._enabled:` | `enabled=False` | Returns dict without writing to stream |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Offline Row Audit)
| Step | Line(s) | Call | Resulting JSONL Line / Dict | Why |
| --- | --- | --- | --- | --- |
| 1 | `15` | `new_trace_id()` | `"99af63253c3448ee"` | 16-char row correlation ID |
| 2 | `60–73` | `trail.record(trace_id=..., row_key="user_001", stage="intake_validate", outcome="ok", latency_ms=0.214)` | `{"latency_ms": 0.21, "outcome": "ok", "stage": "intake_validate", ...}` | Flushed immediately to `audit_trail.jsonl` |
| 3 | `118–121` | `logger.emit(event="claim_row_completed", ...)` | Single-line JSON on `stderr` | Ready for log aggregators (Datadog/CloudWatch) |

### Trace B — Failure / Secret-Leak Attempt
| Step | Line(s) | Call | Resulting State | Why |
| --- | --- | --- | --- | --- |
| 1 | `70` | `trail.record(..., detail="api_key=supersecret123")` | `entry.detail = "api_key=[REDACTED]"` | Redacted before in-memory storage |
| 2 | `35` | `entry.to_dict()` | `data["detail"] = "api_key=[REDACTED]"` | Redacted again before disk write |
| 3 | `117` | `logger.emit(..., detail="token=mysecrettoken")` | `payload["detail"] = "token=[REDACTED]"` | Prevents credential leak to log stream |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Because `append_jsonl` flushes after every `record()`, all completed stages prior to a crash survive on disk in `audit_trail.jsonl`.
- **Resource / Latency Profile:** `self._entries` grows linearly with rows × stages (~4–5 entries per row, ~200 entries for 44 rows — negligible RAM).
- **Security & Privacy Surface:** Secret redaction protects `detail` via `utils.redact_secrets()`, though see Level 1.2 for known regex blind spots (`Bearer`, `?key=`). `row_key` is a user ID (`user_001`), not raw email/SSN.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `uuid.uuid4().hex[:16]`: 16 hex characters = 64 bits of randomness ($2^{64}$ space) — compact for console logs and virtually collision-free within a batch run.
- `round(latency_ms, 2)`: Avoids noisy IEEE-754 floats like `0.21400000000000002` in audit logs.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `artifacts.append_jsonl` (`Level 1.3`), `utils.{iso_utc_now, redact_secrets}` (`Level 1.2`).
- **Forward Pointer Only:** Imported by `claim_review_pipeline.py` (`Level 5.1`, `5.5`) and tested in `test_vision_failover_and_observability.py` (`Level 7.4`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Custom 40-line `StructuredLogger` vs stdlib `logging` / `structlog` — zero config pitfalls, guaranteed JSON-line schema, direct stream injection for unit tests; *rejected* `structlog` to keep deps minimal.
- **Brutally Honest Code Audit:**
  1. `observability.py:45`: `self._entries` retains every entry in memory for the whole run (fine for hundreds/thousands of rows; would need bounding for millions of streaming rows).
  2. `observability.py:118`: `StructuredLogger.emit` is not protected by a `threading.Lock`, so concurrent threads sharing one instance could interleave partial lines (safe today because the pipeline runs sequentially).
  3. `observability.py:35`: Inherits `utils.redact_secrets()`'s blind spot for `?key=...` query params and `Bearer` headers.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why use keyword-only arguments (`*`) on `AuditTrail.record` and `StructuredLogger.emit`?** → With 10 string/bool parameters, positional calls silently swap fields like `stage` and `outcome`; keyword-only params eliminate that entire bug class.
  2. *Debugging:* **Why log JSON to `stderr` instead of `stdout`?** → Because CLI commands write their final structured `RunSummary` JSON to `stdout`, keeping `python -m claim_orchestrator ... | jq .` clean.
  3. *Security:* **Why redact secrets in both `AuditTrail.record` and `AuditEntry.to_dict`?** → Defense in depth: direct `AuditEntry` instantiation still cannot bypass redaction when serialized.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Pass `trace_id="test"` to `AuditTrail` twice and inspect `audit_trail.jsonl` — verify there are 2 separate JSON lines and `trail.entries` returns a copy (`trail.entries.clear()` does not empty the trail).
- **Rebuild-From-Scratch Target:** Rewrite `StructuredLogger.emit()` in 20 lines with secret redaction and optional `latency_ms`.
- **Suggested Bonus Test:** Verify that mutating the list returned by `trail.entries` does not affect subsequent calls to `trail.entries`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why does `AuditTrail.entries` return `list(self._entries)` instead of `self._entries`?
   <details><summary>Reveal Answer</summary>It returns a defensive shallow copy so callers cannot accidentally mutate or clear the internal append-only list.</details>
2. How many bits of randomness are in `uuid.uuid4().hex[:16]`?
   <details><summary>Reveal Answer</summary>64 bits (16 hex characters × 4 bits each).</details>
3. What happens when `StructuredLogger(enabled=False).emit(...)` is called?
   <details><summary>Reveal Answer</summary>It still builds and returns the payload dict, but skips writing to the stream.</details>
4. Pitch `observability.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`observability.py` gives every claim row a 16-hex `trace_id`, records every stage transition in an append-only flushed `audit_trail.jsonl`, and emits secret-redacted single-line JSON logs to `stderr` with latency and fallback flags.</details>

