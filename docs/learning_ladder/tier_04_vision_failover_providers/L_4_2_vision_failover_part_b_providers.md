# Level 4.2 — Vision Failover (Part B): Offline, OpenAI-Compatible, Gemini & Groq Providers

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 4.2 — Vision Failover (Part B): Offline, OpenAI-Compatible, Gemini & Groq Providers`
- **Strict Prerequisites:** `Level 2.1`, `Level 4.1`
- **Exact Source Scope:** `src/claim_orchestrator/vision_failover.py` (Lines 117–554)
  - Classes: `OfflineVisionProvider` (117–200), `OpenAICompatibleVisionProvider` (203–296), `LocalConservativeVisionProvider` (299–304), `GeminiVisionProvider` (307–461), `GroqVisionProvider` (464–554)
- **Mastery Outcomes:**
  1. Explain why `OfflineVisionProvider` validates image files and emits conservative `not_enough_information` instead of faking damage labels.
  2. Compare the wire protocols of OpenAI-compatible (GitHub/OpenRouter), Gemini (`responseSchema` + `urllib`), and Groq (`max_completion_tokens` + `<think>` stripping).
  3. Explain why every live SDK client sets `max_retries=0` and an explicit `timeout`.

---

## Section 2: Plain-English Mental Model & Business "Why"
Think of these 5 providers as **5 specialist appraisers behind one uniform desk window** (`VisionProvider.review_json`):
- **Offline Appraiser (`OfflineVisionProvider`):** Works with the power cut off (no API keys). Checks every photo is real, readable, and under 25 MB, then honestly marks *"needs human/vision review"* rather than guessing.
- **OpenAI-Compatible (`OpenAICompatibleVisionProvider`):** Speaks the standard OpenAI Chat Completions format for **GitHub Models (`gpt-4o`)** and **OpenRouter (`gemma-4-31b-it:free` / `gpt-4o-mini`)**.
- **Gemini (`GeminiVisionProvider`):** Speaks Google's native REST API over stdlib `urllib.request`, passing a strict `responseSchema` so Gemini guarantees valid JSON keys and types.
- **Groq (`GroqVisionProvider`):** Speaks Groq's SDK for ultra-fast **Llama 4 Scout** and **Qwen 3.6 27B**, stripping `<think>...</think>` reasoning tags before JSON extraction.

**Why disable SDK internal retries (`max_retries=0`)?**
Hidden SDK retries multiply wait times behind your router's back (e.g., 3 SDK retries × 2 router retries × 5 providers = 30 stalled calls!). Setting `max_retries=0` keeps ALL retry/failover policy in one visible place: `SequentialVisionRouter`.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Native Structured Outputs (`responseSchema`):** Gemini's `generationConfig.responseSchema` constrains token sampling at the API level to match the exact JSON object schema (10 required fields with explicit types).
2. **`response_format` Fallback:** Some OpenAI-compatible free models reject `response_format={"type": "json_object"}`. Detecting that error and retrying *once* without `response_format` maximizes provider compatibility.
3. **Stripping Reasoning Tags (`re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL)`):** `re.DOTALL` lets `.` match newlines so multi-line reasoning blocks from Qwen 3.6 are stripped completely before JSON parsing.
4. **Lazy SDK Imports:** `from openai import OpenAI` and `from groq import Groq` happen *inside* `review_json()`, so offline mode and unit tests never fail even if those SDKs aren't installed.

```python
# Stripping multi-line <think> blocks before JSON parsing
import re
cleaned = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.DOTALL)
```

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `prompt_text: str`, `image_paths: list[Path]`, provider API key env vars (`GROQ_API_KEY`, `GEMINI_API_KEY`, `GITHUB_TOKEN`, `OPENROUTER_API_KEY`), model env overrides.
- **Outputs:** `VisionReviewResult` populated with `parsed` dict, `provider`, `model`, `raw_text`, token counts, `fallback_used`, and 1-element `attempts` list.
- **Business Invariants Enforced Here:**
  - Every live provider enforces an explicit timeout (`20.0s` OpenAI-compatible, `25.0s` Gemini/Groq) and `max_retries=0`.
  - Every live provider uses `temperature=0` for maximum determinism.
  - Missing API key raises `VisionProviderError` immediately before making any HTTP call.
  - `OfflineVisionProvider` sets `fallback_used=True` and never makes network calls.
- **Side Effects / Disk Writes:** Live providers send outbound HTTPS POST requests and may trigger `normalize_image_for_api` cache writes under `.orchestrate_image_cache/`.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

### `OfflineVisionProvider` (Lines 117–200) & `LocalConservativeVisionProvider` (299–304)
- Loops over `image_paths`, calls `validate_image_file(path)`, records `valid_ids` or `invalid_reasons`.
- Branches: no valid images (`damage_not_visible` + `manual_review_required`), partial invalid images, or all readable images.
- Always emits `evidence_standard_met: False`, `claim_status: "not_enough_information"`, `severity: "unknown"`, `issue_type: "unknown"`, `object_part: "unknown"`, `fallback_used: True`.
- Estimates tokens as `max(1, len(text) // 4)`.
- `LocalConservativeVisionProvider` subclasses `OfflineVisionProvider` with legacy `name`/`model` defaults.

### `OpenAICompatibleVisionProvider` (Lines 203–296)
- Lazy-imports `OpenAI`, checks `os.getenv(self.api_key_env)`.
- Builds client with `base_url`, `timeout=self.timeout_seconds`, `max_retries=0`, and optional `default_headers` (OpenRouter `HTTP-Referer`/`X-Title`).
- Sends `build_openai_compatible_image_content(prompt_text, image_paths, image_detail=self.image_detail)`.
- Sets `temperature=0`, `max_tokens`, `response_format={"type": "json_object"}`.
- On exception: if `_looks_like_response_format_issue(exc)`, strips `response_format` and retries once; otherwise wraps via `_classify_vision_error`.
- Extracts content, runs `_parse_json_object`, captures `usage` tokens and latency.

### `GeminiVisionProvider` (Lines 307–461)
- Calls `https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}` via stdlib `urllib.request`.
- URL-encodes both `model` and `api_key`.
- Builds `parts` interleaving `Image ID: <id>` text + `inline_data` (`mime_type`, base64 `data`).
- Attaches strict `responseSchema` requiring all 10 keys.
- Distinguishes `HTTPError` codes `429/500/502/503/504` (`ProviderUpstreamError`) vs other HTTP errors (`VisionProviderError`), `TimeoutError`/`socket.timeout` (`ProviderTimeoutError`), and `URLError`.
- Joins candidate `parts[].text`, parses via `_parse_json_object`, reads `usageMetadata.{promptTokenCount,candidatesTokenCount}`.

### `GroqVisionProvider` (Lines 464–554)
- Reads `os.getenv(self.model_env, self.model)` when `model_env` is non-empty.
- Lazy-imports `Groq`, creates client with `timeout=self.timeout_seconds`, `max_retries=0`.
- Builds `content_parts` with `Image ID: <id>` + base64 `image_url` (note: omits `detail` field because Groq ignores/rejects it on some models).
- Uses Groq's `max_completion_tokens=self.max_tokens` parameter (not `max_tokens`).
- Strips `<think>.*?</think>` with `re.DOTALL`, then parses via `_parse_json_object`.

### Branch & Exception Matrix
| Provider & Line(s) | Condition / Exception | Trigger Input | Exact Action |
| --- | --- | --- | --- |
| `Offline:146–161` | 0 valid / partial / all readable | Empty or corrupt image | Sets clear reason + `manual_review_required` |
| `OpenAI:227–229` | Missing API key | `GITHUB_TOKEN` unset | Raises `VisionProviderError` |
| `OpenAI:262–269` | `_looks_like_response_format_issue` | OpenRouter free model | Pops `response_format`, retries once |
| `Gemini:401–406` | `HTTPError` 429/5xx vs 4xx | HTTP 503 vs HTTP 400 | `ProviderUpstreamError` vs `VisionProviderError` |
| `Gemini:407–412` | `TimeoutError` / `URLError` | Slow response / DNS fail | `ProviderTimeoutError` / `ProviderUpstreamError` |
| `Gemini:422–423` | Empty candidate text | Safety-blocked response | Raises `VisionProviderError` |
| `Groq:517` | `<think>...</think>` block | Qwen 3.6 response | Stripped via `re.DOTALL` before JSON parse |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (`OfflineVisionProvider` on 1 Readable Car Photo)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `139–141` | `validate_image_file(img_1.jpg)` | `valid_ids=["img_1"]` | File exists, non-empty, <=25 MB |
| 2 | `157–161` | Build reason | `"Offline deterministic mode verified 1 readable image file(s)..."` | Transparent non-hallucinating verdict |
| 3 | `164–175` | Build `parsed` | `claim_status="not_enough_information"`, `valid_image=True`, `fallback_used=True` | Schema-valid conservative output |

### Trace B — Adversarial Path (Qwen 3.6 Truncates `<think>` Past 1200 Tokens)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `508` | `client.chat.completions.create(max_completion_tokens=1200)` | Output cuts off inside `"claim_status": "su` | CoT ate token budget |
| 2 | `517` | `re.sub(r"<think>.*?</think>", "", ...)` | Incomplete JSON remains | Missing closing `}` |
| 3 | `520–524` | `_parse_json_object` fails | Raises `VisionProviderError("Groq returned invalid JSON...")` | Router seamlessly fails over! |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Stateless outbound calls; timeouts cap hang duration at `20–25s` per attempt.
- **Resource / Latency Profile:** Gemini/Groq/OpenAI base64-encode every image in memory per provider attempt (though resized JPEGs are cached on disk!).
- **Security & Privacy Surface:** **Important note:** `GeminiVisionProvider:327` puts `api_key` in the URL query string `?key=...` (required by Google's REST API), so never log the raw `url` string!

---

## Section 8: Rule, Math, or Prompt Anatomy
- `max_tokens = 1200`: Enough for concise 10-key JSON (~250–400 tokens) with headroom; protects against runaway generation.
- `temperature = 0`: Reduces non-deterministic enum variance across reruns.
- `len(text) // 4`: Standard rough token approximation (≈4 characters per English token) used when APIs don't return exact usage.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `image_utils` (`2.1`), Part A (`4.1`).
- **Forward Pointer Only:** Orchestrated by `SequentialVisionRouter` (`4.3`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Native `urllib.request` for Gemini vs `google-genai` SDK — zero extra dependency and exact control over `responseSchema`, at the cost of manual HTTP error parsing.
- **Brutally Honest Code Audit:**
  1. `vision_failover.py:327`: Gemini API key is placed in the URL query string; Google's API also accepts `x-goog-api-key` header, which reduces accidental URL-logging leakage.
  2. `vision_failover.py:420`: `data = json.loads(body)` is not wrapped in `try/except json.JSONDecodeError` (a malformed 200 HTML proxy page would raise raw `JSONDecodeError` instead of `VisionProviderError`).
  3. `vision_failover.py:173`: `valid_image: all_readable or bool(valid_ids)` evaluates to `True` even if 1 of 2 images failed `validate_image_file`.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why set `max_retries=0` on the OpenAI and Groq SDKs?** → To prevent multiplicative hidden retry storms; all retry counts, backoff, and failover order live explicitly in `SequentialVisionRouter`.
  2. *Debugging:* **Why did Qwen 3.6 fail more often than Llama 4 Scout?** → Qwen emitted verbose `<think>` reasoning blocks that exhausted `max_completion_tokens=1200` and truncated the JSON mid-field.
  3. *Security:* **Why prefer `x-goog-api-key` header over `?key=` in REST calls?** → Headers are rarely logged by proxies, HTTP clients, or exception tracebacks, unlike URLs.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -c "from pathlib import Path; from claim_orchestrator.vision_failover import OfflineVisionProvider; print(OfflineVisionProvider().review_json('hi', [Path('missing.jpg')]).parsed)"`. Observe `damage_not_visible` + `valid_image: False`.
- **Rebuild-From-Scratch Target:** Rewrite `OfflineVisionProvider.review_json()` (40 lines) with per-image validation.
- **Suggested Bonus Test:** Mock `urllib.request.urlopen` returning HTTP `503` and assert `GeminiVisionProvider` raises `ProviderUpstreamError` (not generic `VisionProviderError`).

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why does `OfflineVisionProvider` emit `not_enough_information` instead of guessing `"supported"`?
   <details><summary>Reveal Answer</summary>Without a vision model inspecting pixels, claiming damage is supported or contradicted would fabricate evidence; conservative NEI with `manual_review_required` preserves integrity.</details>
2. Which Groq API parameter replaces OpenAI's `max_tokens`?
   <details><summary>Reveal Answer</summary>`max_completion_tokens` (line 510).</details>
3. Why does `OpenAICompatibleVisionProvider` retry once after popping `response_format`?
   <details><summary>Reveal Answer</summary>Some OpenAI-compatible endpoints/models reject `response_format={"type": "json_object"}` as unsupported.</details>
4. Pitch Vision Failover Part B in 30 seconds.
   <details><summary>Reveal Answer</summary>Part B implements 4 concrete adapters behind `VisionProvider`: an offline file-validating baseline, an OpenAI-compatible adapter (GitHub/OpenRouter), a stdlib-`urllib` Gemini adapter with `responseSchema`, and a Groq adapter with `<think>` stripping — all with explicit timeouts, `temperature=0`, and `max_retries=0`.</details>

