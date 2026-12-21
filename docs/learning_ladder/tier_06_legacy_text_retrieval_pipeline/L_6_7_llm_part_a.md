# Level 6.7 — `llm.py` (Part A): Legacy Text Provider Adapters & Error Classification

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.7 — llm.py (Part A): Legacy Text Provider Adapters & Error Classification`
- **Strict Prerequisites:** `Level 6.5` (`rules.py`), `Level 6.6` (`prompts.py`)
- **Exact Source Scope:** `src/claim_orchestrator/llm.py` (Lines 1–260)
  - Exceptions: `ProviderError`, `ProviderTimeoutError`, `ProviderUpstreamError` + `_classify_text_provider_error`
  - Protocol: `Provider`
  - Classes: `RuleBasedProvider`, `CompatibleProviderSpec`, `OpenAICompatibleProvider`, `CompatibleFallbackProvider`, `AnthropicProvider`
- **Mastery Outcomes:**
  1. Explain how `CompatibleFallbackProvider` remembers the last working provider (`self.active_index`) to avoid retrying a dead primary on every row!
  2. Compare `RuleBasedProvider` (zero network, deterministic) vs live SDK providers.

---

## Section 2: Plain-English Mental Model & Business "Why"
`llm.py` Part A is the **text-only adapter pool** for the legacy support-triage pipeline. Unlike `SequentialVisionRouter`, `CompatibleFallbackProvider` is **sticky**: once provider #2 succeeds, it promotes provider #2 to the front of the line (`self.active_index = index`) for subsequent rows.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Sticky Failover (`active_index`):** Cuts wasted calls when the primary provider goes down mid-batch by remembering whichever backup succeeded last.
2. **Typed Error Classification (`_classify_text_provider_error`):** Maps timeouts → `ProviderTimeoutError`, HTTP 429/502/503/504 → `ProviderUpstreamError`, everything else → `ProviderError`.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- Every provider implements `generate(contract, row, query, hits) -> dict[str, str]`.
- `RuleBasedProvider` is pure; live providers make outbound HTTP calls with `temperature=0`, retries, and linear backoff.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 22–44:** Typed `ProviderError` / `ProviderTimeoutError` / `ProviderUpstreamError` + `_classify_text_provider_error`.
- **Lines 47–96 (`RuleBasedProvider`):** Deterministic zero-API baseline reusing `infer_product_area`, `classify_request_type`, `build_direct_response`, `build_direct_justification`.
- **Lines 99–169 (`OpenAICompatibleProvider`):** Retries up to `retries=3` with `quiet_delay_seconds=0.6` on attempt 1 and `backoff_seconds * (attempt - 1)` on retries; classifies errors cleanly.
- **Lines 172–210 (`CompatibleFallbackProvider`):** Sticky `active_index` promoted to index 0 of `ordered_indexes`.
- **Lines 213–260 (`AnthropicProvider`):** Lazy-imports `anthropic`, requires `ANTHROPIC_API_KEY`, joins `text` blocks from `message.content`.

| Line(s) | Condition / Exception | Trigger | Exact Action |
| --- | --- | --- | --- |
| `35–36` | `TimeoutError` / `"timeout"` | Slow API | Returns `ProviderTimeoutError` |
| `37–42` | `429/502/503/504` / rate limit | Transient upstream | Returns `ProviderUpstreamError` |
| `149–153` | Attempt 1 vs retry | Retry loop | `0.6s` quiet delay vs linear backoff |
| `185–190` | `self.active_index` valid | Prior failover | Moves winning provider to front |
| `209–210` | All providers failed | Total outage | Raises combined `ProviderError` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `RuleBasedProvider.generate(...)` → instant `dict[str, str]` with zero network calls.
- **Trace B (Sticky Failover):** Provider 0 fails, Provider 1 succeeds → `self.active_index = 1` → next row tries Provider 1 **first**.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- `AnthropicProvider` and `OpenAICompatibleProvider` use lazy SDK imports and read keys strictly from env vars. **Note:** `OpenAICompatibleProvider` does not pass an explicit `timeout=` to `OpenAI(...)` (unlike `vision_failover.py`).

---

## Section 8: Rule, Math, or Prompt Anatomy
- Retry sleep: `quiet_delay_seconds = 0.6` on attempt 1 (smooths RPM spikes); `backoff_seconds * (attempt - 1)` (`2s`, `4s`) on retries.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `contracts` (`6.1`), `prompts.build_messages` (`6.6`), `rules` (`6.4`, `6.5`), `utils.project_root` (`1.2`).
- **Forward Pointer:** Part B (`6.8`), `pipeline.py` (`6.10`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Sticky `active_index` in `CompatibleFallbackProvider` outperforms `SequentialVisionRouter`'s stateless loop during prolonged primary outages!
- **Brutally Honest Code Audit:**
  1. `llm.py:143`: `OpenAI(api_key=..., base_url=...)` does **not** set an explicit `timeout=` (relies on SDK default).
  2. `llm.py:201-202`: Mutates `self.name` and `self.model` to the last winning provider (not thread-safe).
- **3 MNC Interview Questions:**
  1. *Architecture:* **Why is `CompatibleFallbackProvider`'s `active_index` better than always restarting at index 0?** → Avoids wasting a timeout/429 call per row on a dead primary.
  2. *Design:* **Why lazy-import `anthropic` and `openai` inside `generate()`?** → Keeps offline `rule-based` mode and tests 100% stdlib-only.
  3. *Debugging:* **What happens if `OpenAICompatibleProvider` runs with `retries=3` against a bad API key (401)?** → Still retries 3 times because it doesn't short-circuit non-transient errors (unlike `SequentialVisionRouter`).

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_llm_provider_setup.py -v`.
- **Rebuild-From-Scratch Target:** Rewrite `CompatibleFallbackProvider.generate()` (30 lines) preserving sticky `active_index`.
- **Suggested Bonus Test:** Verify `CompatibleFallbackProvider` only calls the dead primary once across 3 consecutive rows.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. What does `self.active_index` optimize in `CompatibleFallbackProvider`?
   <details><summary>Reveal Answer</summary>It remembers the last provider that succeeded and promotes it to the front of the list on subsequent rows.</details>
2. Which provider requires zero API keys and zero external packages?
   <details><summary>Reveal Answer</summary>`RuleBasedProvider`.</details>
3. Compare `OpenAICompatibleProvider` retries vs `SequentialVisionRouter` retries.
   <details><summary>Reveal Answer</summary>`SequentialVisionRouter` only retries `ProviderTimeoutError`/`ProviderUpstreamError`, while `OpenAICompatibleProvider` retries any caught exception up to `self.retries`.</details>
4. Pitch `llm.py` Part A in 30 seconds.
   <details><summary>Reveal Answer</summary>Part A defines the legacy text `Provider` Protocol, typed timeout/upstream errors, deterministic `RuleBasedProvider`, OpenAI-compatible and Anthropic adapters, and a sticky `CompatibleFallbackProvider`.</details>

