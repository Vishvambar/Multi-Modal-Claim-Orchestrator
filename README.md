# Multi-Modal Claim Orchestrator (`claim_orchestrator`)

An image-first, fault-tolerant, **offline-first** pipeline for verifying damage claims (`car`, `laptop`, `package`) using submitted photographs, a customer-support claim conversation, user risk history, and minimum evidence requirements.

## Architecture

```text
+-----------------------------------------------------------------------+
| Inputs (Immutable Raw Data)                                           |
|  claims.csv | user_history.csv | evidence_requirements.csv | images/  |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 1: Intake & Safe Path Validation (image_utils.py)               |
|  - Validate TOML contract (14 required columns, allowed enums)        |
|  - Block ../ traversal, symlink escapes, URLs, null bytes, >25 MB     |
|  - Enforce max_images_per_row & atomic resume checkpoint              |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 2: Deterministic Extraction & Context (multimodal_helpers.py)   |
|  - Parse user_claim -> issue_type_guess, object_part_guess            |
|  - Join user_history.csv (risk context only)                          |
|  - Score & select top-5 evidence_requirements.csv rules               |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 3: Image Preprocessing (image_utils.py)                         |
|  - Magic-byte MIME detection (JPEG/PNG/WEBP/GIF/AVIF)                 |
|  - AVIF -> JPEG conversion cached in .orchestrate_image_cache/        |
|  - Auto-downscale > 2 MB to 1024x1024 (LANCZOS, q=85)                 |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 4: Vision Review via Provider Interface (vision_failover.py)    |
|  - Offline mode (--offline / ORCH_OFFLINE=true): deterministic check  |
|  - Live mode: SequentialVisionRouter (explicit timeouts + retries)    |
|    groq_llama -> gemini -> github_models -> openrouter -> groq_qwen   |
|  - Typed errors: ProviderTimeoutError / ProviderUpstreamError         |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 5: Deterministic Verification Gate (claim_review_pipeline.py)   |
|  - Enum clamping, supporting_image_ids allow-list, invariant checks   |
|  - Conservative fallback on missing/unsafe images or failed failover  |
+-----------------------------------+-----------------------------------+
                                    |
                                    v
+-----------------------------------------------------------------------+
| Stage 6: Atomic Persistence, Audit Trail & Evaluation                 |
|  - Atomic output.csv checkpoint (tmp + fsync + os.replace)            |
|  - Append-only audit_trail.jsonl (trace_id, stage, latency_ms, rule)  |
|  - Structured JSON logs (secret-redacted)                             |
|  - manifest.json, claim_reviews.jsonl, run_transcript.md              |
+-----------------------------------------------------------------------+
```

## Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r code/requirements.txt
pip install -e . --no-deps
cp .env.example .env
```

## Quick Start

### 1. Offline Mode (Zero API Keys Required)

```bash
# Multimodal claim review on sample_claims.csv (deterministic offline check)
python -m claim_orchestrator run-claims --contract challenge/current/contract.toml --offline --structured-logs

# Or via standalone code/ entrypoint
python code/evaluation/main.py --offline --max-rows 5 --output code/evaluation/sample_predictions.csv

# Legacy text-retrieval demo
python -m claim_orchestrator demo --provider rule-based
```

### 2. Live Vision Failover Mode

Set at least one provider key in `.env` (or `code/.env`) and disable offline mode (`ORCH_OFFLINE=false`):

```bash
python code/main.py --output output.csv
```

Resume is enabled by default (`ORCH_RESUME_OUTPUT=true`): re-running skips already checkpointed rows safely.

### 3. Evaluate Predictions

```bash
python -m claim_orchestrator evaluate-claims \
  --expected dataset/sample_claims.csv \
  --predicted code/evaluation/sample_predictions.csv
```

### 4. Tests & Compile Check

```bash
python -m compileall -q src code/src code/main.py code/evaluation tests
python -m unittest discover -s tests -p 'test_*.py' -v
```

### 5. Docker (Offline Default)

```bash
docker build -t claim-orchestrator .
docker run --rm -v "$(pwd)/dataset:/app/dataset:ro" claim-orchestrator
```

## Sample Smoke Output

See [docs/sample_smoke_output.json](docs/sample_smoke_output.json) for a verified offline smoke run output, including run summary and sample `audit_trail.jsonl` entries.

## Environment Variables (Live Mode Only)

| Variable | Default | Purpose |
| --- | --- | --- |
| `ORCH_OFFLINE` | `false` (`true` in `.env.example` / Docker) | Force deterministic offline provider |
| `GROQ_API_KEY` | — | Groq API key for Llama & Qwen vision |
| `GROQ_MODEL` | `meta-llama/llama-4-scout-17b-16e-instruct` | Primary Groq vision model |
| `GROQ_QWEN_MODEL` | `qwen/qwen3.6-27b` | Secondary Groq vision model |
| `GEMINI_API_KEY` | — | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini vision model |
| `GITHUB_TOKEN` | — | GitHub Models token |
| `GITHUB_MODEL` | `gpt-4o` | GitHub Models vision model |
| `OPENROUTER_API_KEY` | — | OpenRouter API key |
| `OPENROUTER_MODEL` | `google/gemma-4-31b-it:free` | OpenRouter vision model |
| `ORCH_PROVIDER_ORDER` | `github_models,gemini,openrouter` | Comma-separated provider failover order |
| `ORCH_VISION_MAX_RETRIES` | `1` | Transient retry count per provider |
| `ORCH_VISION_RETRY_BACKOFF_SECONDS` | `1` | Linear backoff base for transient retries |
| `ORCH_VISION_COOLDOWN_SECONDS` | `15` | Delay between full failover cycles |
| `ORCH_VISION_MAX_CYCLES` | `2` | Maximum full failover cycles |
| `ORCH_ROW_DELAY_SECONDS` | `3` | Inter-row throttle in live mode (always `0` offline) |
| `ORCH_RESUME_OUTPUT` | `true` | Skip already completed rows in `output.csv` |
| `ORCH_IMAGE_DETAIL` | `auto` | OpenAI-compatible image detail (`auto`/`low`/`high`) |
| `ORCH_USE_FEW_SHOT` | `false` | Prepend `multimodal_few_shot.md` examples |

## Honest Failure Modes

- **Offline mode does not interpret pixels:** It validates image presence, readability, file size limits, path safety, schemas, context extraction, and audit trails, emitting `not_enough_information` + `manual_review_required`.
- **Upstream rate limits & latency:** Free-tier vision APIs can throttle or return `429`/`503`; sequential failover preserves completion at the cost of higher runtime (~20 min for 44 rows).
- **Ambiguous/unusable images:** Missing, corrupt, oversized (>25 MB), or path-traversal image entries are safely rejected and escalated to `not_enough_information` rather than crashing or leaking local files.
