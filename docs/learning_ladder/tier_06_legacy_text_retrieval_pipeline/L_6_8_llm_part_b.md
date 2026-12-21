# Level 6.8 — `llm.py` (Part B): JSON Helpers, Provider Specs & `make_provider` Factory

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.8 — llm.py (Part B): JSON Helpers, Provider Specs & make_provider Factory`
- **Strict Prerequisites:** `Level 6.7`
- **Exact Source Scope:** `src/claim_orchestrator/llm.py` (Lines 261–508)
  - Helpers: `_json_messages`, `_call_openai_compatible_chat`, `_looks_like_response_format_issue`, `_clean_json_content`, `_stringify_json_value`, `_parse_json_object`, `_require_env`
  - Registry & Factory: `_compatible_specs`, `_resolve_compatible_provider`, `_maybe_generic_compatible_provider`, `_auto_compatible_providers`, `make_provider`
- **Mastery Outcomes:**
  1. List all 8 compatible providers supported by `auto` mode (`cerebras`, `groq`, `openrouter`, `deepseek`, `fireworks`, `sambanova`, `xai`, `openai`).
  2. Trace the model-name precedence order in `_resolve_compatible_provider`.

---

## Section 2: Plain-English Mental Model & Business "Why"
Part B is the **universal adapter box** for legacy text providers: whether a developer has a Cerebras key, Groq key, DeepSeek key, OpenAI key, or custom self-hosted vLLM endpoint (`OPENAI_COMPAT_*`), `make_provider()` builds the right adapter cleanly without changing a line of pipeline code.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Declarative Registry (`_compatible_specs()`):** All 8 OpenAI-compatible endpoints differ only by `(name, api_key_env, model_env, base_url, default_model, use_json_mode)` — zero copy-pasted adapter classes!
2. **Value Stringification (`_stringify_json_value`):** Flattens nested JSON values to strings so every key in the returned `dict[str, str]` fits CSV cells cleanly.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `name: str`, `model: str | None`, provider env vars.
- **Outputs:** `Provider` instance or `ProviderError`.
- **Invariants:** Unknown provider names fail loudly (`Unsupported provider: ...`); `compat` requires both `base_url` and `model`.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 261–348:** Appends strict JSON instruction without mutating original messages; calls chat completions with `response_format` fallback; cleans code fences & trailing commas; parses JSON object; stringifies values.
- **Lines 350–454:** `_compatible_specs()` (8 endpoints), `_resolve_compatible_provider()` (precedence: `model_override` → `spec.model_env` → `ORCH_MODEL` → `spec.default_model`), `_maybe_generic_compatible_provider()` (supports `OPENAI_COMPAT_*` or `LLM_*`), `_auto_compatible_providers()`.
- **Lines 457–508 (`make_provider`):** Dispatches `rule-based`, `anthropic`, `openai`, `compat`/`openai-compatible`, `auto`/`auto-compatible`, else raises `ProviderError`.

| Line(s) | Condition | Trigger | Exact Action |
| --- | --- | --- | --- |
| `287–293` | `_looks_like_response_format_issue` | Unsupported `json_object` | Pops `response_format`, retries once |
| `332–335` | `json.JSONDecodeError` | Prose around JSON | Slices `find("{")..rfind("}")` |
| `418–421` | Missing `base_url` or `model` in `compat` | Incomplete env | Raises `ProviderError` |
| `499–506` | `auto` with no keys | Empty env | Raises descriptive `ProviderError` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `make_provider("compat", None)` with `OPENAI_COMPAT_{API_KEY,BASE_URL,MODEL}` → returns `OpenAICompatibleProvider(name="compat", ...)`.
- **Trace B (Failure Path):** `make_provider("compat", None)` with only `OPENAI_COMPAT_API_KEY` → raises `ProviderError`.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Pure config/parsing helpers; keys stay in env vars only. Note `_parse_json_object` uses simpler `find("{")..rfind("}")` (unlike `vision_failover._parse_json_object`'s brace counter).

---

## Section 8: Rule, Math, or Prompt Anatomy
- Model resolution precedence: CLI `--model` > `<PROVIDER>_MODEL` > `ORCH_MODEL` > `spec.default_model`.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** Part A (`6.7`).
- **Forward Pointer:** `pipeline.py` (`6.10`) and `test_llm_provider_setup.py` (`7.6`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Spec-driven registry vs 8 subclasses — drastically less code and trivial to add new OpenAI-compatible hosts.
- **Brutally Honest Code Audit:** `llm.py:332-335` duplicates JSON parsing with a weaker `find("{")..rfind("}")` heuristic instead of reusing `vision_failover`'s brace counter.
- **3 MNC Interview Questions:**
  1. *Design:* **How do you add a new OpenAI-compatible provider like Together AI to `llm.py`?** → Append one `CompatibleProviderSpec(...)` entry inside `_compatible_specs()`.
  2. *Edge Case:* **What happens when an LLM returns `"score": 0.9` in legacy mode?** → `_stringify_json_value` converts `0.9` to `"0.9"` so the dict stays strictly `dict[str, str]`.
  3. *Debugging:* **What is the precedence order when both `--model` and `OPENAI_MODEL` are set?** → CLI `--model` wins (line 403).

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Test `make_provider("unknown", None)` and verify it raises `ProviderError("Unsupported provider: unknown")`.
- **Rebuild-From-Scratch Target:** Add a helper unit test verifying `model_override` beats `ORCH_MODEL` and `spec.default_model`.
- **Suggested Bonus Test:** Verify `_stringify_json_value(None)` returns `""` and `_stringify_json_value(["a", "b"])` returns JSON `'["a", "b"]'`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. How many providers are registered in `_compatible_specs()`?
   <details><summary>Reveal Answer</summary>Eight: `cerebras`, `groq`, `openrouter`, `deepseek`, `fireworks`, `sambanova`, `xai`, and `openai`.</details>
2. What does `_parse_json_object` in `llm.py` return for `{"a": 1, "b": None}`?
   <details><summary>Reveal Answer</summary>`{"a": "1", "b": ""}` via `_stringify_json_value`.</details>
3. Why does `_maybe_generic_compatible_provider` raise `ProviderError` instead of returning `None` when `API_KEY` is set without `BASE_URL`?
   <details><summary>Reveal Answer</summary>Fail-fast: setting an API key signals intent to use `compat`, so partial misconfiguration should error loudly rather than silently disappear.</details>
4. Pitch `llm.py` Part B in 30 seconds.
   <details><summary>Reveal Answer</summary>Part B holds JSON cleanup/stringification helpers, a declarative 8-provider OpenAI-compatible spec registry, generic `compat` support, and the `make_provider()` factory with strict model-override precedence.</details>

