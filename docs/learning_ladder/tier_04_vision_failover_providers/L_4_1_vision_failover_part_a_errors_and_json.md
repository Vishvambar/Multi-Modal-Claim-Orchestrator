# Level 4.1 — Vision Failover (Part A): Typed Errors, Contracts & Brace-Counting JSON Extractor

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 4.1 — Vision Failover (Part A): Typed Errors, Contracts & Brace-Counting JSON Extractor`
- **Strict Prerequisites:** `Level 2.1` (`image_utils.py`)
- **Exact Source Scope:** `src/claim_orchestrator/vision_failover.py` (Lines 1–116 and Lines 616–705)
  - Exceptions: `VisionProviderError`, `ProviderTimeoutError`, `ProviderUpstreamError`
  - Error helpers: `_classify_vision_error`, `_is_transient_error`, `_looks_like_response_format_issue`
  - Contracts: `VisionAttempt`, `VisionReviewResult` (+ `to_dict`), `VisionProvider` (`Protocol`)
  - JSON parsing: `_clean_json_content`, `_parse_json_object`
- **Mastery Outcomes:**
  1. Distinguish fatal errors (bad API key, HTTP 400) from transient errors (`ProviderTimeoutError`, `ProviderUpstreamError`).
  2. Trace the string-aware, escape-aware brace-counting loop inside `_parse_json_object` line by line.
  3. Explain why `VisionProvider` uses `typing.Protocol` (structural typing) instead of an abstract base class.

---

## Section 2: Plain-English Mental Model & Business "Why"
Every vision LLM API speaks slightly differently and breaks in messy ways:
- Sometimes the network hangs (`TimeoutError`) or returns `429 Rate Limit` / `503 Service Unavailable`.
- Sometimes the model wraps valid JSON inside ```` ```json ... ``` ````, adds trailing commas (`"low",}`), or chatters *"Sure! Here is the analysis: {...} Hope this helps!"*.

Part A builds two defensive layers:
1. **Error Triage Nurse:** Classifies raw exceptions into typed buckets — transient (worth retrying) vs fatal (move on immediately).
2. **Surgical JSON Extractor:** Strips fences/trailing commas, tries fast `json.loads()`, and falls back to a **string-aware brace counter** that finds the exact balanced `{...}` object even if JSON string values themselves contain `}`!

**What breaks if Part A is buggy?**
A naive regex like `r"\{.*\}"` grabs too much when trailing prose has braces or breaks on `}` inside `"note": "a } b"`. Untyped exceptions prevent retrying timeouts cleanly without retrying bad API keys forever.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Exception Hierarchy:** `ProviderTimeoutError` and `ProviderUpstreamError` both subclass `VisionProviderError(RuntimeError)`. Callers can catch `ProviderTimeoutError` specifically, or catch `VisionProviderError` for any provider failure.
2. **Structural Subtyping (`typing.Protocol`):** Any class implementing `name: str`, `configured_model() -> str`, and `review_json(prompt_text, image_paths) -> VisionReviewResult` satisfies `VisionProvider` — no inheritance boilerplate required (test stubs work automatically!).
3. **Why String-Aware Brace Counting Beats `re.search`:** Inside JSON string literals like `"reason": "seen } clearly"`, the `}` does NOT close the object. Tracking `in_string` and `escape` skips braces inside strings cleanly.
4. **Trailing Comma Cleanup (`re.sub(r",\s*([}\]])", r"\1", cleaned)`):** Turns invalid JSON `{"a": 1,}` into valid `{"a": 1}`.

```python
# Minimal string-aware brace counter logic
if escape: escape = False; continue
if char == "\\": escape = True; continue
if char == '"': in_string = not in_string; continue
if not in_string:
    brace_count += (char == "{") - (char == "}")
```

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** Raw exceptions (`_classify_vision_error`), raw LLM text strings (`_parse_json_object`).
- **Outputs:** Typed `VisionProviderError` subclasses, `bool` (`_is_transient_error`), `VisionAttempt` / `VisionReviewResult` dataclasses, parsed `dict[str, Any]`.
- **Business Invariants Enforced Here:**
  - `_parse_json_object` **always** returns a `dict` or raises `VisionProviderError` (never returns a JSON list/string/int or `None`).
  - `_is_transient_error` returns `True` **only** for `ProviderTimeoutError` and `ProviderUpstreamError`.
  - `VisionReviewResult.to_dict()` converts nested `VisionAttempt` slots cleanly via `asdict`.
- **Side Effects / Disk Writes:** Pure logic — zero disk/network side effects.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 26–71 (typed exceptions & classifier)
class VisionProviderError(RuntimeError): ...
class ProviderTimeoutError(VisionProviderError): ...
class ProviderUpstreamError(VisionProviderError): ...

def _classify_vision_error(provider_name: str, exc: Exception) -> VisionProviderError:
    if isinstance(exc, (ProviderTimeoutError, ProviderUpstreamError)):
        return exc
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return ProviderTimeoutError(f"{provider_name} timed out: {exc}")
    message = str(exc)
    lowered = message.lower()
    if "timeout" in lowered or "timed out" in lowered:
        return ProviderTimeoutError(f"{provider_name} timed out: {message}")
    if any(token in lowered for token in (
        "429", "500", "502", "503", "504",
        "rate limit", "too many requests", "temporarily unavailable",
        "service unavailable", "overloaded", "connection reset", "connection error",
    )):
        return ProviderUpstreamError(f"{provider_name} upstream error: {message}")
    if isinstance(exc, VisionProviderError):
        return exc
    return VisionProviderError(f"{provider_name} error: {message}")

def _is_transient_error(exc: VisionProviderError) -> bool:
    return isinstance(exc, (ProviderTimeoutError, ProviderUpstreamError))
```
Normalizes SDK-specific exceptions (`openai`, `groq`, `urllib`, `socket`) into one consistent exception hierarchy.

```python
# Lines 74–113 (dataclasses & Protocol)
@dataclass(slots=True)
class VisionAttempt:
    provider: str
    model: str
    success: bool
    error: str = ""
    error_type: str = ""
    latency_seconds: float = 0.0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    image_count: int = 0

@dataclass(slots=True)
class VisionReviewResult:
    parsed: dict[str, Any]
    provider: str
    model: str
    raw_text: str
    prompt_tokens: int | None
    completion_tokens: int | None
    fallback_used: bool = False
    attempts: list[VisionAttempt] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["attempts"] = [asdict(attempt) for attempt in self.attempts]
        return data

class VisionProvider(Protocol):
    name: str
    def configured_model(self) -> str: ...
    def review_json(self, prompt_text: str, image_paths: list[Path]) -> VisionReviewResult: ...
```
Defines the clean provider contract and attempt telemetry schema.

```python
# Lines 616–701 (response-format detection & JSON extractor)
def _looks_like_response_format_issue(exc: Exception) -> bool:
    message = str(exc).lower()
    return ("response_format" in message or "json_object" in message
            or "unsupported" in message or "not support" in message)

def _clean_json_content(content: str) -> str:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json|[a-zA-Z0-9_-]*)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    return cleaned.strip()

def _parse_json_object(content: str) -> dict[str, Any]:
    cleaned = _clean_json_content(content)
    parsed: Any = None
    direct_parse_ok = False
    try:
        parsed = json.loads(cleaned)
        direct_parse_ok = True
    except json.JSONDecodeError:
        direct_parse_ok = False

    if direct_parse_ok and isinstance(parsed, dict):
        return parsed

    start = cleaned.find("{")
    if start == -1:
        raise VisionProviderError("Vision model response did not contain valid JSON.")

    brace_count = 0
    in_string = False
    escape = False
    end = -1
    for i in range(start, len(cleaned)):
        char = cleaned[i]
        if escape:
            escape = False
            continue
        if char == "\\":
            escape = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if not in_string:
            if char == "{":
                brace_count += 1
            elif char == "}":
                brace_count -= 1
                if brace_count == 0:
                    end = i
                    break

    if end == -1:
        end = cleaned.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise VisionProviderError("Vision model response did not contain a complete JSON object.")
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError as exc:
        raise VisionProviderError(f"Vision model response contained invalid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise VisionProviderError("Vision model response JSON was not an object.")
    return parsed
```

### Branch & Exception Matrix
| Line(s) | Condition / Exception | Trigger Input | Exact Action / Return |
| --- | --- | --- | --- |
| `39–40` | Already `Timeout`/`Upstream` | Re-classified error | Returned unchanged |
| `41–46` | `TimeoutError`/`socket.timeout`/text | `"Request timed out"` | `ProviderTimeoutError` |
| `47–64` | HTTP 429/500/502/503/504 keywords | `"HTTP 503 overloaded"` | `ProviderUpstreamError` |
| `627–629` | Starts with ```` ``` ```` | Fenced markdown JSON | Strips opening & closing fences |
| `644–645` | Direct `json.loads` returns `dict` | Clean JSON | Fast-path return |
| `648–649` | `start == -1` | `"No damage found"` | Raises `VisionProviderError` |
| `658–677` | Balanced `{...}` with string/escape tracking | `'hi {"a": "x } y"} bye'` | Extracts exact slice `cleaned[start:end+1]` |
| `680–681` | `end == -1` (unclosed brace) | Truncated JSON | Falls back to `rfind("}")` then fails in `json.loads` |
| `694–695` | `not isinstance(parsed, dict)` | `"[1, 2, 3]"` | Raises `VisionProviderError` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Fenced JSON With Trailing Comma)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `626–630` | `_clean_json_content('```json\n{"claim_status": "supported",}\n```')` | `'{"claim_status": "supported"}'` | Strips fence + trailing comma |
| 2 | `638–645` | `json.loads(cleaned)` | `{"claim_status": "supported"}` | Fast path succeeds |

### Trace B — Adversarial Path (Noisy Prose + `}` Inside JSON String)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `638–642` | `json.loads('Note {"note": "a } b"} end')` | `direct_parse_ok = False` | Surrounding prose fails direct parse |
| 2 | `647` | `start = cleaned.find("{")` | `start = 5` | Finds opening `{` |
| 3 | `657–677` | Loop hits `}` inside `"a } b"` | `in_string == True` → ignored! | Brace count stays `1` |
| 4 | `676–677` | Loop hits closing `}` | `brace_count == 0`, `end = 19` | Exact object extracted |
| 5 | `689` | `json.loads('{"note": "a } b"}')` | `{"note": "a } b"}` | Valid dict returned |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Pure functions; zero state mutation.
- **Resource / Latency Profile:** O(N) single pass over response string (typically `<2 KB`, microseconds).
- **Security & Privacy Surface:** `json.loads` is completely safe (no `eval`). Notice `_clean_json_content` trailing-comma regex `,\s*([}\]])` could touch a literal `",}"` inside a JSON string value on rare text (minor edge case).

---

## Section 8: Rule, Math, or Prompt Anatomy
- Transient token list includes HTTP `429` (rate limit), `500/502/503/504` (server faults), and connection resets — all retried cleanly. Notice `400`, `401`, `403`, `404` are **excluded** because retrying bad auth or malformed payloads wastes time and quota.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `image_utils` (`Level 2.1`, used in Part B).
- **Forward Pointer Only:** Used by Part B (`4.2`), Part C (`4.3`), `claim_review_pipeline.py` (`5.5`), and tested in `test_vision_failover_and_observability.py` (`7.4`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Custom 45-line brace-counting parser vs `json-repair` third-party library — zero extra deps, strictly rejects truncated objects instead of silently guessing missing fields!
- **Brutally Honest Code Audit:**
  1. `vision_failover.py:630`: `re.sub(r",\s*([}\]])", r"\1", cleaned)` runs *before* string-aware parsing, so a string literal containing `", }"` would lose its comma.
  2. `vision_failover.py:47-63`: Substring matching `"500"` could falsely classify an error message mentioning `"token limit 5000"` as `ProviderUpstreamError`! Checking regex `\b(429|500|502|503|504)\b` is safer.
  3. `vision_failover.py:680-681`: When `end == -1`, `cleaned.rfind("}")` simply retries a doomed slice before failing cleanly in `json.loads` (harmless, slightly redundant).
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why exclude HTTP 401/403/400 from `_is_transient_error`?** → Those are deterministic client/auth errors; retrying them adds latency and burns rate-limit quota with zero chance of succeeding.
  2. *Debugging:* **How does `_parse_json_object` handle a model outputting `}` inside a justification string?** → It tracks `in_string` and `escape` booleans per character, ignoring `{` and `}` whenever `in_string` is `True`.
  3. *Python:* **Why use `typing.Protocol` for `VisionProvider`?** → Structural typing keeps providers decoupled and makes unit-test stubs clean dataclasses without inheriting from framework base classes.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Pass `'Note {"status": "supported", "msg": "a } b"} trailing'` to `_parse_json_object` and verify it returns `{"status": "supported", "msg": "a } b"}`. Then pass `'{"status": "sup'` (truncated) and confirm `VisionProviderError`.
- **Rebuild-From-Scratch Target:** Rewrite `_parse_json_object()` (40 lines) handling escapes (`\"`), strings, and nested objects `{ "a": { "b": 1 } }`.
- **Suggested Bonus Test:** Test escaped quotes inside strings: `'{"msg": "he said \\"} hi"} trailing'`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Which two exception classes trigger transient retries in `SequentialVisionRouter`?
   <details><summary>Reveal Answer</summary>`ProviderTimeoutError` and `ProviderUpstreamError`.</details>
2. Why does `_parse_json_object` track `escape` in addition to `in_string`?
   <details><summary>Reveal Answer</summary>So an escaped quote `\"` inside a JSON string does not mistakenly toggle `in_string` to `False`.</details>
3. Name one bug with checking `"500" in lowered` inside `_classify_vision_error`.
   <details><summary>Reveal Answer</summary>A non-HTTP error message like `"max 5000 tokens exceeded"` contains `"500"` as a substring and would be misclassified as a transient upstream error.</details>
4. Pitch Vision Failover Part A in 30 seconds.
   <details><summary>Reveal Answer</summary>Part A defines the `VisionProvider` Protocol, typed attempt/result dataclasses, a transient-vs-fatal exception classifier (`ProviderTimeoutError`, `ProviderUpstreamError`), and a string-aware brace-counting JSON extractor that safely strips fences and trailing commas.</details>

