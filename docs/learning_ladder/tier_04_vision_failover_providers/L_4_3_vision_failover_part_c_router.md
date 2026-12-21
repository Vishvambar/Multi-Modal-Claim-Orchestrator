# Level 4.3 — Vision Failover (Part C): `SequentialVisionRouter` & Factory

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 4.3 — Vision Failover (Part C): SequentialVisionRouter & Factory`
- **Strict Prerequisites:** `Level 4.1`, `Level 4.2`
- **Exact Source Scope:** `src/claim_orchestrator/vision_failover.py` (Lines 555–615 and Lines 706–792)
  - Class: `SequentialVisionRouter` (`review`, `last_attempts_as_dicts`)
  - Functions: `_env_truthy`, `make_sequential_vision_router`
- **Mastery Outcomes:**
  1. Trace the 3-level loop (`cycle` → `provider` → `retry_index`) and explain exact exit conditions.
  2. Calculate worst-case latency when all 5 providers time out across 2 cycles with transient retries.
  3. Trace how `make_sequential_vision_router` handles `ORCH_OFFLINE`, `ORCH_PROVIDER_ORDER`, missing keys, and unregistered providers.

---

## Section 2: Plain-English Mental Model & Business "Why"
Imagine calling a towing company with 5 backup numbers on a fridge magnet:
- You dial number 1 (`groq_llama`). If the line is busy (`429`) or drops (`timeout`), you try it **once more** after a short pause (`retry_backoff_seconds`).
- Still failing? You immediately dial number 2 (`gemini`), then `github_models`, `openrouter`, and `groq_qwen`.
- If *every* number is busy, you wait `cooldown_seconds` and run through the magnet one more cycle (`max_cycles`).
- When **no** live API keys exist (or `ORCH_OFFLINE=true`), the factory hands you `OfflineVisionProvider` so the pipeline never crashes on a fresh laptop.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **3-Level Bounded Failover State Machine:**
   - Outer loop: `cycle` (`1..max_cycles`) — handles temporary global congestion via `cooldown_seconds`.
   - Middle loop: `provider_index, provider` — ordered fallback priority.
   - Inner loop: `retry_index` (`0..max_transient_retries`) — retries *only* transient errors (`ProviderTimeoutError`, `ProviderUpstreamError`).
2. **Linear Backoff:** `self.retry_backoff_seconds * (retry_index + 1)` sleeps 1s on retry 1, 2s on retry 2, etc.
3. **`fallback_used` Signal:** Set to `True` whenever `provider_index > 0 or cycle > 1 or retry_index > 0` — making every degraded/retried decision visible in `audit_trail.jsonl`!
4. **Order Preservation + Unlisted Append:** `providers = [available[name] for name in order if name in available]` followed by any configured provider omitted from `ORCH_PROVIDER_ORDER`.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `prompt_text`, `image_paths`, env vars (`ORCH_OFFLINE`, `ORCH_PROVIDER_ORDER`, `ORCH_IMAGE_DETAIL`, `ORCH_VISION_COOLDOWN_SECONDS`, `ORCH_VISION_MAX_CYCLES`, `ORCH_VISION_MAX_RETRIES`, `ORCH_VISION_RETRY_BACKOFF_SECONDS`, `GROQ_API_KEY`, `GROQ_MODEL`, `GROQ_QWEN_MODEL`, `GITHUB_TOKEN`, `GEMINI_API_KEY`, `OPENROUTER_API_KEY`).
- **Outputs:** `VisionReviewResult` (with full `attempts` history) or raises `VisionProviderError` summarizing all failures.
- **Business Invariants Enforced Here:**
  - `self.last_attempts` is reset at the start of every `review()` call.
  - Non-transient errors (`VisionProviderError` without `Timeout`/`Upstream`) break the inner retry loop immediately (zero wasted retries).
  - Empty provider list in factory always falls back to `[OfflineVisionProvider()]`.
- **Side Effects / Disk Writes:** Calls `time.sleep()` on retry backoff and inter-cycle cooldown; delegates outbound HTTP calls to providers.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 557–613 (SequentialVisionRouter)
@dataclass(slots=True)
class SequentialVisionRouter:
    providers: list[VisionProvider]
    cooldown_seconds: float = 15.0
    max_cycles: int = 2
    max_transient_retries: int = 1
    retry_backoff_seconds: float = 1.0
    last_attempts: list[VisionAttempt] = field(default_factory=list)

    def review(self, prompt_text: str, image_paths: list[Path]) -> VisionReviewResult:
        if not self.providers:
            raise VisionProviderError("No vision providers are configured.")

        self.last_attempts = []
        failures: list[str] = []
        for cycle in range(1, self.max_cycles + 1):
            for provider_index, provider in enumerate(self.providers):
                for retry_index in range(self.max_transient_retries + 1):
                    started = time.perf_counter()
                    try:
                        result = provider.review_json(prompt_text, image_paths)
                        self.last_attempts.extend(result.attempts)
                        result.attempts = list(self.last_attempts)
                        if provider_index > 0 or cycle > 1 or retry_index > 0:
                            result.fallback_used = True
                        return result
                    except VisionProviderError as exc:
                        latency_seconds = time.perf_counter() - started
                        failure = VisionAttempt(
                            provider=provider.name,
                            model=provider.configured_model(),
                            success=False,
                            error=str(exc),
                            error_type=type(exc).__name__,
                            latency_seconds=round(latency_seconds, 3),
                            image_count=len(image_paths),
                        )
                        self.last_attempts.append(failure)
                        failures.append(f"{provider.name}: {exc}")
                        if _is_transient_error(exc) and retry_index < self.max_transient_retries:
                            if self.retry_backoff_seconds > 0:
                                time.sleep(self.retry_backoff_seconds * (retry_index + 1))
                            continue
                        break

            if cycle < self.max_cycles and self.cooldown_seconds > 0:
                time.sleep(self.cooldown_seconds)

        raise VisionProviderError(
            "All configured vision providers failed after sequential failover: "
            + " | ".join(failures)
        )

    def last_attempts_as_dicts(self) -> list[dict[str, Any]]:
        return [asdict(attempt) for attempt in self.last_attempts]
```

```python
# Lines 704–792 (_env_truthy & make_sequential_vision_router)
def _env_truthy(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}

def make_sequential_vision_router(
    *,
    max_tokens: int = 1200,
    offline: bool | None = None,
) -> SequentialVisionRouter:
    order = [item.strip() for item in os.getenv(
        "ORCH_PROVIDER_ORDER", "github_models,gemini,openrouter"
    ).split(",") if item.strip()]
    use_offline = offline if offline is not None else _env_truthy("ORCH_OFFLINE", "false")
    if use_offline or order in (["offline"], ["mock"]):
        return SequentialVisionRouter(
            providers=[OfflineVisionProvider()],
            cooldown_seconds=0.0,
            max_cycles=1,
            max_transient_retries=0,
            retry_backoff_seconds=0.0,
        )
    # Registers groq_qwen (GROQ_QWEN_MODEL), groq_llama (GROQ_MODEL),
    # github_models (GITHUB_MODEL), gemini (GEMINI_MODEL), openrouter (OPENROUTER_MODEL)
    ...
    providers = [available[name] for name in order if name in available]
    providers.extend(provider for name, provider in available.items() if name not in order)
    if not providers:
        providers.append(OfflineVisionProvider())
    return SequentialVisionRouter(
        providers=providers,
        cooldown_seconds=float(os.getenv("ORCH_VISION_COOLDOWN_SECONDS", "15")),
        max_cycles=int(os.getenv("ORCH_VISION_MAX_CYCLES", "2")),
        max_transient_retries=int(os.getenv("ORCH_VISION_MAX_RETRIES", "1")),
        retry_backoff_seconds=float(os.getenv("ORCH_VISION_RETRY_BACKOFF_SECONDS", "1")),
    )
```

### Branch & Exception Matrix
| Line(s) | Condition | Trigger Input | Exact Action |
| --- | --- | --- | --- |
| `567–568` | `not self.providers` | Empty router | Raises `VisionProviderError` |
| `581–582` | `provider_index > 0 or cycle > 1 or retry_index > 0` | Backup or retry succeeded | Marks `result.fallback_used = True` |
| `597–601` | `_is_transient_error(exc)` & retries left | Timeout / 429 / 503 | Sleeps backoff and `continue`s |
| `601` | Fatal error or retries exhausted | Bad JSON / 401 | `break`s to next provider |
| `603–604` | `cycle < max_cycles and cooldown > 0` | All providers failed cycle 1 | Sleeps `cooldown_seconds` |
| `606–609` | All cycles exhausted | Total outage | Raises combined `VisionProviderError` |
| `719–726` | `use_offline or order in (["offline"], ["mock"])` | `--offline` or `ORCH_OFFLINE=true` | Returns zero-delay `OfflineVisionProvider` router |
| `783–784` | `not providers` (no API keys set) | Empty `.env` | Appends `OfflineVisionProvider()` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Primary Timeout → Retry 503 → Secondary Succeeds)
| Step | Line(s) | Loop State | Event | `self.last_attempts` Length |
| --- | --- | --- | --- | --- |
| 1 | `576` | `cycle=1, idx=0, retry=0` | `primary` raises `ProviderTimeoutError` | 1 |
| 2 | `597–600` | transient & `0 < 1` | Sleeps `backoff * 1`, retries `primary` | 1 |
| 3 | `576` | `cycle=1, idx=0, retry=1` | `primary` raises `ProviderUpstreamError(503)` | 2 |
| 4 | `601` | `retry=1` exhausted | `break`s to `secondary` | 2 |
| 5 | `576–583` | `cycle=1, idx=1, retry=0` | `secondary` succeeds; `fallback_used=True` | 3 (returned!) |

### Trace B — Failure Path (All Providers Fail Every Cycle)
| Step | Line(s) | Loop State | Event | Outcome |
| --- | --- | --- | --- | --- |
| 1 | `573–601` | `cycle=1`, all providers | Each records failure in `last_attempts` | Continues |
| 2 | `603–604` | End of cycle 1 | Sleeps `cooldown_seconds` | Enters cycle 2 |
| 3 | `606–609` | End of cycle 2 | Raises `VisionProviderError("All configured...")` | Pipeline emits conservative NEI fallback |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Worst-Case Latency Math (defaults):** 5 providers × (1 + 1 retry) × ~25s timeout × 2 cycles + 15s cooldown ≈ **~515 seconds (~8.5 min)** for a single pathological row if every provider hangs! Setting `ORCH_VISION_MAX_CYCLES=1` and `ORCH_VISION_MAX_RETRIES=0` caps worst-case per row to ~115s.
- **Security & Privacy Surface:** `make_sequential_vision_router` reads keys purely from env vars and never stores/logs them. `result.attempts` stores `error` text (which is sanitized via `AuditTrail` if logged).

---

## Section 8: Rule, Math, or Prompt Anatomy
- Linear retry backoff: `sleep = retry_backoff_seconds * (retry_index + 1)`.
- Worst-case calls per row: `max_cycles * len(providers) * (max_transient_retries + 1)`.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** Part A (`4.1`), Part B (`4.2`).
- **Forward Pointer Only:** Called by `claim_review_pipeline.run_claim_review` (`5.5`) and tested in `test_vision_failover_and_observability.py` (`7.4`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Sequential failover vs parallel hedging — sequential uses **1×** API quota (crucial on free tiers); parallel hedging reduces tail latency but burns **N×** tokens per row.
- **Brutally Honest Code Audit:**
  1. `vision_failover.py:557-605`: No **circuit breaker**! If Groq hits its daily 500k token limit at row 20, rows 21–44 still waste one failed Groq call per row before falling over to Gemini.
  2. `vision_failover.py:561`: Shared mutable `self.last_attempts` makes a single router instance **not thread-safe** for concurrent workers.
  3. `vision_failover.py:720`: Checking `order in (["offline"], ["mock"])` only triggers if offline/mock is the *sole* entry in `ORCH_PROVIDER_ORDER`.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why add a circuit breaker to `SequentialVisionRouter`?** → Once a provider returns a quota-exhaustion `429` (daily TPD limit), skipping it for the next N minutes saves 24+ wasted requests and latency across a 44-row batch.
  2. *Latency:* **What is the worst-case latency formula for one row?** → `max_cycles * num_providers * (max_transient_retries + 1) * timeout + backoff + cooldown`.
  3. *Concurrency:* **How would you make `SequentialVisionRouter` thread-safe?** → Return attempts inside a raised `VisionProviderError` subclass (or local list) instead of mutating `self.last_attempts` on the shared router instance.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_vision_failover_and_observability.py -v` and inspect `test_failover_retries_transient_timeout_then_falls_back_on_503`.
- **Rebuild-From-Scratch Target:** Rewrite `SequentialVisionRouter.review()` with a **simple per-provider cooldown dict (circuit breaker)** that skips providers returning `429` for 60 seconds.
- **Suggested Bonus Test:** Assert that a non-transient `VisionProviderError` on `primary` calls `primary` **once** (no retry) before moving to `secondary`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. When is `result.fallback_used` set to `True`?
   <details><summary>Reveal Answer</summary>Whenever `provider_index > 0 or cycle > 1 or retry_index > 0` (line 581).</details>
2. What does `make_sequential_vision_router(offline=False)` return if **zero** API key env vars are set?
   <details><summary>Reveal Answer</summary>A router containing `[OfflineVisionProvider()]` (lines 783–784).</details>
3. Why does the router currently waste calls on rows 21–44 after Groq hits its daily token limit?
   <details><summary>Reveal Answer</summary>Because it lacks a circuit breaker/cooldown state across rows — it always restarts at `provider_index = 0`.</details>
4. Pitch `SequentialVisionRouter` in 30 seconds.
   <details><summary>Reveal Answer</summary>`SequentialVisionRouter` runs a bounded 3-level failover loop (cycles × ordered providers × transient retries) with explicit linear backoff, full attempt telemetry, `fallback_used` tracking, and automatic offline deterministic fallback when offline or unconfigured.</details>

