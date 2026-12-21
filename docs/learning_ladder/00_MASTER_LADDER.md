# `claim_orchestrator` — Master Learning Ladder

An exhaustive, textbook-grade, bottom-up engineering study guide covering **every canonical file, prompt, test, and deployment asset** in `claim_orchestrator`.

> **Single Source of Truth Note:** The legacy duplicate directories `code/src/` and `code/configs/` were deleted in commit `ef4846f`. `src/claim_orchestrator/` and `configs/prompts/` are now the **sole canonical source of truth**. `code/main.py`, `code/evaluation/main.py`, and `code/evaluation/experiment_loop.py` import directly from the installed `claim_orchestrator` package.

---

## 1. End-to-End Architecture — Multi-Modal Evidence Review Pipeline

```text
+-------------------------------------------------------------------------+
| Immutable Input Dataset                                                 |
|  claims.csv | user_history.csv | evidence_requirements.csv | images/    |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
| Tier 1: Contracts, Paths, Atomic I/O & Observability                    |
|  claim_review_config.py | utils.py | artifacts.py | observability.py    |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
| Tier 2: Input Safety & Image Preprocessing (image_utils.py)             |
|  validate_relative_image_path | resolve_safe_image_path (block ../)     |
|  25 MB cap | magic-byte MIME | AVIF->JPEG cache | >2 MB LANCZOS resize  |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
| Tier 3: Deterministic Enrichment & Prompt Suite                         |
|  multimodal_helpers.py (issue/part guess, history flags, top-5 reqs)    |
|  configs/prompts/multimodal_{system,review,few_shot,verify}.md          |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
| Tier 4: Vision Review via Provider Interface (vision_failover.py)       |
|  Offline: OfflineVisionProvider (zero API keys, conservative verdict)   |
|  Live: SequentialVisionRouter (timeouts + bounded transient retries)    |
|    groq_llama -> gemini -> github_models -> openrouter -> groq_qwen     |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
| Tier 5: Orchestrator & Set-Aware Evaluation                             |
|  claim_review_pipeline.py (checkpoint/resume, normalize, verify_gate,   |
|    audit_trail.jsonl, manifest.json, evaluation_report.md)              |
|  multimodal_evaluation.py (order-independent semicolon set accuracy)    |
+------------------------------------+------------------------------------+
                                     |
                                     v
+-------------------------------------------------------------------------+
| Verified Outputs                                                        |
|  output.csv (14 cols) | audit_trail.jsonl | manifest.json | transcript  |
+-------------------------------------------------------------------------+
```

## 2. Mini Architecture — Legacy Text-Retrieval Pipeline (`examples/demo_challenge/`)

```text
tasks.csv + corpus/*.md + contract.toml
  -> contracts.py (load_contract)
  -> corpus.py (load_chunks)
  -> retrieval.py (LexicalIndex BM25-like scoring)
  -> rules.py (area/type/escalation gates)
  -> prompts.py (system/solve/verify templates)
  -> llm.py (RuleBased / OpenAICompatible / AutoFallback / Anthropic)
  -> pipeline.py (run_contract / inspect_contract)
  -> evaluation.py (evaluate_csv)
  -> artifacts/runs/<timestamp>/ (output.csv, manifest.json, evidence)
```

## 3. Topological Module Dependency Graph (Bottom-Up)

```text
Tier 1 (Zero-dependency bricks & contracts)
├── pyproject.toml / code/requirements.txt / .env.example / .gitignore
├── utils.py
├── artifacts.py              <- utils.py
├── observability.py          <- artifacts.py, utils.py
└── claim_review_config.py    <- utils.py, (contracts.OutputField)

Tier 2 (Image safety & normalization)
└── image_utils.py            <- stdlib + optional pillow/pillow_avif

Tier 3 (Domain helpers & prompt templates)
├── multimodal_helpers.py     <- image_utils.py, utils.py, (retrieval.tokenize)
└── configs/prompts/multimodal_{system,review,few_shot,verify}.md

Tier 4 (Vision provider abstraction & failover router)
└── vision_failover.py        <- image_utils.py

Tier 5 (Flagship multimodal orchestrator & evaluator)
├── claim_review_pipeline.py  <- artifacts, claim_review_config, contracts.RunSummary,
│                                image_utils, multimodal_evaluation, multimodal_helpers,
│                                observability, prompts.read_prompt, utils, vision_failover
└── multimodal_evaluation.py  <- utils.py

Tier 6 (Preserved legacy text-retrieval baseline)
├── contracts.py              <- utils.py
├── corpus.py                 <- contracts.py, utils.py
├── retrieval.py              <- contracts.py
├── rules.py                  <- contracts.py, retrieval.py, utils.py
├── prompts.py                <- contracts.py, utils.py
├── llm.py                    <- contracts.py, prompts.py, rules.py, utils.py
├── evaluation.py             <- utils.py
└── pipeline.py               <- artifacts, contracts, corpus, evaluation,
                                 llm, retrieval, rules, utils

Tier 7 (Entrypoints, standalone scripts, tests & infra)
├── __main__.py, cli.py
├── code/main.py, code/evaluation/{main,experiment_loop}.py
├── tests/*.py (9 test modules, 28 tests)
└── Dockerfile, .github/workflows/ci.yml, docs/adr/001-*.md, docs/sample_smoke_output.json
```

## 4. Complete Ordered Checklist of Micro-Levels

| Status | Level ID | File Link | Exact Source File & Line Range | Prerequisites | Est. Study Time |
| --- | --- | --- | --- | --- | --- |
| [x] | `1.1` | [L_1_1_packaging_deps_and_env.md](tier_01_foundations/L_1_1_packaging_deps_and_env.md) | `pyproject.toml` (1–22), `code/requirements.txt` (1–4), `.env.example` (1–42), `code/.env.example` (1–33), `.gitignore` (1–39) | None — Starting Point | 15 min |
| [x] | `1.2` | [L_1_2_utils.md](tier_01_foundations/L_1_2_utils.md) | `src/claim_orchestrator/utils.py` (1–85) | `1.1` | 15 min |
| [x] | `1.3` | [L_1_3_artifacts.md](tier_01_foundations/L_1_3_artifacts.md) | `src/claim_orchestrator/artifacts.py` (1–108) | `1.2` | 20 min |
| [x] | `1.4` | [L_1_4_observability.md](tier_01_foundations/L_1_4_observability.md) | `src/claim_orchestrator/observability.py` (1–122) | `1.2`, `1.3` | 20 min |
| [x] | `1.5` | [L_1_5_claim_review_config.md](tier_01_foundations/L_1_5_claim_review_config.md) | `src/claim_orchestrator/claim_review_config.py` (1–132), `challenge/current/contract.toml` (1–117) | `1.2` | 25 min |
| [x] | `2.1` | [L_2_1_image_utils.md](tier_02_security_and_image_prep/L_2_1_image_utils.md) | `src/claim_orchestrator/image_utils.py` (1–192) | `1.1`, `1.2` | 30 min |
| [x] | `3.1` | [L_3_1_multimodal_helpers.md](tier_03_domain_helpers_and_prompts/L_3_1_multimodal_helpers.md) | `src/claim_orchestrator/multimodal_helpers.py` (1–197) | `1.2`, `2.1` | 25 min |
| [x] | `3.2` | [L_3_2_multimodal_prompts.md](tier_03_domain_helpers_and_prompts/L_3_2_multimodal_prompts.md) | `configs/prompts/multimodal_{system,review,few_shot,verify}.md` (all lines) | `1.5`, `3.1` | 25 min |
| [x] | `4.1` | [L_4_1_vision_failover_part_a_errors_and_json.md](tier_04_vision_failover_providers/L_4_1_vision_failover_part_a_errors_and_json.md) | `src/claim_orchestrator/vision_failover.py` (1–116, 616–705) | `2.1` | 30 min |
| [x] | `4.2` | [L_4_2_vision_failover_part_b_providers.md](tier_04_vision_failover_providers/L_4_2_vision_failover_part_b_providers.md) | `src/claim_orchestrator/vision_failover.py` (117–554) | `4.1` | 40 min |
| [x] | `4.3` | [L_4_3_vision_failover_part_c_router.md](tier_04_vision_failover_providers/L_4_3_vision_failover_part_c_router.md) | `src/claim_orchestrator/vision_failover.py` (555–615, 706–792) | `4.1`, `4.2` | 30 min |
| [x] | `5.1` | [L_5_1_claim_review_pipeline_part_a_checkpointing.md](tier_05_multimodal_pipeline_and_eval/L_5_1_claim_review_pipeline_part_a_checkpointing.md) | `src/claim_orchestrator/claim_review_pipeline.py` (1–165) | `1.3`, `1.4`, `1.5` | 25 min |
| [x] | `5.2` | [L_5_2_claim_review_pipeline_part_b_paths_and_prompts.md](tier_05_multimodal_pipeline_and_eval/L_5_2_claim_review_pipeline_part_b_paths_and_prompts.md) | `src/claim_orchestrator/claim_review_pipeline.py` (166–365) | `2.1`, `3.1`, `3.2`, `5.1` | 30 min |
| [x] | `5.3` | [L_5_3_claim_review_pipeline_part_c_normalization.md](tier_05_multimodal_pipeline_and_eval/L_5_3_claim_review_pipeline_part_c_normalization.md) | `src/claim_orchestrator/claim_review_pipeline.py` (366–635) | `5.2` | 35 min |
| [x] | `5.4` | [L_5_4_claim_review_pipeline_part_d_verify_and_reporting.md](tier_05_multimodal_pipeline_and_eval/L_5_4_claim_review_pipeline_part_d_verify_and_reporting.md) | `src/claim_orchestrator/claim_review_pipeline.py` (220–275, 636–775) | `5.3` | 25 min |
| [x] | `5.5` | [L_5_5_claim_review_pipeline_part_e_orchestrator.md](tier_05_multimodal_pipeline_and_eval/L_5_5_claim_review_pipeline_part_e_orchestrator.md) | `src/claim_orchestrator/claim_review_pipeline.py` (776–1155) | `4.3`, `5.1`–`5.4` | 40 min |
| [x] | `5.6` | [L_5_6_multimodal_evaluation.md](tier_05_multimodal_pipeline_and_eval/L_5_6_multimodal_evaluation.md) | `src/claim_orchestrator/multimodal_evaluation.py` (1–104) | `1.2`, `5.5` | 20 min |
| [x] | `6.1` | [L_6_1_contracts.md](tier_06_legacy_text_retrieval_pipeline/L_6_1_contracts.md) | `src/claim_orchestrator/contracts.py` (1–147) | `1.2` | 20 min |
| [x] | `6.2` | [L_6_2_corpus.md](tier_06_legacy_text_retrieval_pipeline/L_6_2_corpus.md) | `src/claim_orchestrator/corpus.py` (1–81) | `6.1` | 15 min |
| [x] | `6.3` | [L_6_3_retrieval.md](tier_06_legacy_text_retrieval_pipeline/L_6_3_retrieval.md) | `src/claim_orchestrator/retrieval.py` (1–100) | `6.1` | 20 min |
| [x] | `6.4` | [L_6_4_rules_part_a.md](tier_06_legacy_text_retrieval_pipeline/L_6_4_rules_part_a.md) | `src/claim_orchestrator/rules.py` (1–160) | `6.1`, `6.3` | 20 min |
| [x] | `6.5` | [L_6_5_rules_part_b.md](tier_06_legacy_text_retrieval_pipeline/L_6_5_rules_part_b.md) | `src/claim_orchestrator/rules.py` (161–312) | `6.4` | 20 min |
| [x] | `6.6` | [L_6_6_prompts.md](tier_06_legacy_text_retrieval_pipeline/L_6_6_prompts.md) | `src/claim_orchestrator/prompts.py` (1–51), `configs/prompts/{system,solve,verify}.md` | `6.1` | 15 min |
| [x] | `6.7` | [L_6_7_llm_part_a.md](tier_06_legacy_text_retrieval_pipeline/L_6_7_llm_part_a.md) | `src/claim_orchestrator/llm.py` (1–255) | `6.5`, `6.6` | 30 min |
| [x] | `6.8` | [L_6_8_llm_part_b.md](tier_06_legacy_text_retrieval_pipeline/L_6_8_llm_part_b.md) | `src/claim_orchestrator/llm.py` (256–508) | `6.7` | 30 min |
| [x] | `6.9` | [L_6_9_evaluation.md](tier_06_legacy_text_retrieval_pipeline/L_6_9_evaluation.md) | `src/claim_orchestrator/evaluation.py` (1–72) | `1.2` | 15 min |
| [x] | `6.10` | [L_6_10_pipeline_part_a.md](tier_06_legacy_text_retrieval_pipeline/L_6_10_pipeline_part_a.md) | `src/claim_orchestrator/pipeline.py` (1–135) | `1.3`, `6.2`–`6.9` | 25 min |
| [x] | `6.11` | [L_6_11_pipeline_part_b.md](tier_06_legacy_text_retrieval_pipeline/L_6_11_pipeline_part_b.md) | `src/claim_orchestrator/pipeline.py` (136–257) | `6.10` | 25 min |
| [x] | `7.1` | [L_7_1_cli_and_main.md](tier_07_entrypoints_tests_and_infra/L_7_1_cli_and_main.md) | `src/claim_orchestrator/__main__.py` (1–4), `src/claim_orchestrator/cli.py` (1–160) | `5.5`, `5.6`, `6.9`, `6.11` | 25 min |
| [x] | `7.2` | [L_7_2_code_entrypoints.md](tier_07_entrypoints_tests_and_infra/L_7_2_code_entrypoints.md) | `code/main.py` (1–236), `code/evaluation/main.py` (1–79), `code/evaluation/experiment_loop.py` (1–119) | `5.5`, `7.1` | 30 min |
| [x] | `7.3` | [L_7_3_tests_security_image_helpers.md](tier_07_entrypoints_tests_and_infra/L_7_3_tests_security_image_helpers.md) | `tests/test_image_utils.py`, `tests/test_security_and_image_utils.py`, `tests/test_multimodal_helpers.py` | `2.1`, `3.1` | 25 min |
| [x] | `7.4` | [L_7_4_tests_failover_and_observability.md](tier_07_entrypoints_tests_and_infra/L_7_4_tests_failover_and_observability.md) | `tests/test_vision_failover_and_observability.py` (1–171) | `1.4`, `4.3` | 25 min |
| [x] | `7.5` | [L_7_5_tests_multimodal_integration_and_eval.md](tier_07_entrypoints_tests_and_infra/L_7_5_tests_multimodal_integration_and_eval.md) | `tests/test_claim_review_integration.py` (1–328), `tests/test_multimodal_evaluation.py` (1–59) | `5.5`, `5.6`, `7.1` | 30 min |
| [x] | `7.6` | [L_7_6_tests_legacy_baseline.md](tier_07_entrypoints_tests_and_infra/L_7_6_tests_legacy_baseline.md) | `tests/test_retrieval.py`, `tests/test_llm_provider_setup.py`, `tests/test_demo_pipeline.py` | `6.8`, `6.11` | 25 min |
| [x] | `7.7` | [L_7_7_infra_ci_adr_and_smoke.md](tier_07_entrypoints_tests_and_infra/L_7_7_infra_ci_adr_and_smoke.md) | `Dockerfile`, `.github/workflows/ci.yml`, `docs/adr/001-completion-and-architecture-decisions.md`, `docs/sample_smoke_output.json` | `7.1`–`7.6` | 30 min |

**Total Planned:** 35 Micro-Levels across 7 Tiers (~14.5 hours of deep self-study).
