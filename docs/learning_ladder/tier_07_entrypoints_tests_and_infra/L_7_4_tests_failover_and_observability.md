# Level 7.4 — Unit Tests: Vision Failover, JSON Parser & Observability

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 7.4 — Unit Tests: Vision Failover, JSON Parser & Observability`
- **Strict Prerequisites:** `Level 1.4`, `Level 4.3`
- **Exact Source Scope:** `tests/test_vision_failover_and_observability.py` (Lines 1–171 — 6 tests)
- **Mastery Outcomes:**
  1. Explain how `_StubProvider` simulates sequential failures (`ProviderTimeoutError` → `ProviderUpstreamError` → success) with zero network access.
  2. Verify secret redaction in both `AuditTrail` and `StructuredLogger`.

---

## Section 2: Plain-English Mental Model & Business "Why"
This test file is the **flight simulator** for network chaos — proving retries, 503 failover, noisy JSON extraction, offline routing, Groq model overrides, and secret redaction all work cleanly without spending a single token.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
- **Fake/Stub Implementing `Protocol`:** `_StubProvider` is a simple `@dataclass` implementing `name`, `configured_model()`, and `review_json()` — satisfying `VisionProvider` structurally with zero inheritance!
- **`io.StringIO()` Stream Injection:** Captures `StructuredLogger` output in memory and parses it with `json.loads()` to verify exact JSON schema and secret redaction.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- Zero network calls, zero repo writes (temp dir for `audit_trail.jsonl`).

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- `_StubProvider` (lines 26–60): Cycles through `outcomes: list[object]` raising exceptions or returning `VisionReviewResult`.
- 6 tests:
  1. `test_offline_mode_router_returns_deterministic_provider` (`ORCH_OFFLINE=true`)
  2. `test_groq_model_env_override_is_respected` (`GROQ_MODEL` & `GROQ_QWEN_MODEL`)
  3. `test_failover_retries_transient_timeout_then_falls_back_on_503` (asserts `primary.calls==2`, `secondary.calls==1`, `fallback_used=True`, exact `error_type` tags!)
  4. `test_parse_json_object_handles_think_tags_fences_and_noise` (fences + trailing comma, `}` inside string, missing JSON error)
  5. `test_audit_trail_is_append_only_and_redacts_secrets` (`api_key=supersecret123` → `[REDACTED]`)
  6. `test_structured_logger_emits_redacted_json_line` (`token=mysecrettoken` → `[REDACTED]`, `latency_ms=12.35`)

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A:** `primary` raises `ProviderTimeoutError` then `ProviderUpstreamError(503)` → router retries once, then fails over to `secondary` → 3 `VisionAttempt` records logged!
- **Trace B:** `detail="api_key=supersecret123"` → `supersecret123` absent from `audit_trail.jsonl`, `[REDACTED]` present.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Runs in `<0.01s` with `cooldown_seconds=0.0, retry_backoff_seconds=0.0`.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `patch.dict(os.environ, ..., clear=True)` isolates every test from developer `.env` leakage.

---

## Section 9: Dependency & Call-Graph Map
- Tests `observability.py` (`1.4`) and `vision_failover.py` (`4.1`–`4.3`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Injecting `_StubProvider` into `SequentialVisionRouter` tests real failover orchestration cleanly without brittle monkeypatching.
- **Brutally Honest Code Audit:** Does not yet test `<think>...</think>` stripping inside `GroqVisionProvider` directly or `GeminiVisionProvider` HTTP 503 mapping (mocking `urlopen`).
- **3 MNC Interview Questions:**
  1. *Testing:* **Why use `clear=True` in `patch.dict(os.environ, ...)`?** → Prevents a developer's real `.env` keys from making tests pass or fail inconsistently across machines.
  2. *Design:* **How does `io.StringIO()` improve observability testability?** → Lets tests assert exact serialized JSON lines without capturing global `sys.stderr`.
  3. *Coverage:* **What additional failover edge case would you add next?** → A test proving fatal non-transient errors do NOT trigger retry on `primary`.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_vision_failover_and_observability.py -v`.
- **Rebuild-From-Scratch Target:** Add a 7th test asserting `max_cycles=2` sleeps cooldown once when all providers fail.
- **Suggested Bonus Test:** Verify `GroqVisionProvider` strips `<think>...</think>` via a mocked client.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why are `primary.calls == 2` and `len(result.attempts) == 3` in the failover test?
   <details><summary>Reveal Answer</summary>`primary` failed once with `ProviderTimeoutError`, retried once (`ProviderUpstreamError`), then `secondary` succeeded on attempt 3.</details>
2. What does `clear=True` do in `patch.dict(os.environ, ..., clear=True)`?
   <details><summary>Reveal Answer</summary>Temporarily clears existing env vars so the test runs in a completely isolated environment.</details>
3. What value does `latency_ms=12.345` serialize to in `StructuredLogger.emit`?
   <details><summary>Reveal Answer</summary>`12.35` (rounded to 2 decimals).</details>
4. Pitch this test file in 30 seconds.
   <details><summary>Reveal Answer</summary>Six isolated offline tests prove `OfflineVisionProvider` routing, Groq env overrides, transient retry + 503 failover telemetry, string-aware JSON extraction, append-only redacted `AuditTrail`, and `StructuredLogger` JSON formatting.</details>

