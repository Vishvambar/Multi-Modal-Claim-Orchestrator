# Level 1.5 — `claim_review_config.py` & `challenge/current/contract.toml`

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 1.5 — claim_review_config.py & challenge/current/contract.toml`
- **Strict Prerequisites:** `Level 1.2` (`utils.py`: `resolve_path`) — plus note that `OutputField` dataclass is imported from `contracts.py:11-16` (`name`, `description`, `required=True`, `allowed_values=[]`), which is covered in full at `Level 6.1`.
- **Exact Source Scope:**
  - `src/claim_orchestrator/claim_review_config.py` (Lines 1–132 — entire file)
    - Dataclasses: `MultimodalPromptPaths`, `VisionSettings`, `ClaimReviewRuleSettings`, `ClaimReviewConfig` (`output_header`, `to_dict`, `find_field`)
    - Constant: `REQUIRED_COLUMNS` (14 required output fields)
    - Functions: `_validate_config`, `load_claim_review_config`
  - `challenge/current/contract.toml` (Lines 1–117 — full production contract schema)
- **Mastery Outcomes:**
  1. List all 14 required output columns and identify which 2 are semicolon-delimited set columns.
  2. Trace how `tomllib.loads` populates typed nested dataclasses (`prompts`, `vision`, `rules`, `output_fields`).
  3. Explain why `_validate_config` checks case-insensitive duplicates and missing required columns at startup (fail-fast).

---

## Section 2: Plain-English Mental Model & Business "Why"
`claim_review_config.py` + `contract.toml` are the **strict customs checklist and blueprint** at the front door of the pipeline. Instead of burying allowed enums (`dent`, `scratch`, `front_bumper`, `supported`, `contradicted`, `not_enough_information`) inside scattered Python files, everything lives in **one declarative TOML contract**.

**What breaks if contract validation is missing?**
A typo in a TOML contract (like omitting `severity` or duplicating `risk_flags`) wouldn't crash until row 44 after spending 20 minutes and thousands of vision tokens. Fail-fast validation catches it in `<1 ms` before a single API call fires.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Stdlib `tomllib` (Python 3.11+):** Parses TOML natively into nested dicts/lists — zero third-party dependency.
2. **Dictionary Unpacking (`VisionSettings(**data.get("vision", {}))`):** Maps TOML table keys directly onto dataclass fields, using dataclass defaults for omitted keys.
3. **Fail-Fast Validation:** Checking invariants immediately on startup (`_validate_config`) prevents wasted network calls and partial corrupt outputs.
4. **Case-Insensitive Duplicate Detection:** `len(lowered) != len(set(lowered))` catches subtle collisions like `"Severity"` and `"severity"`.

```python
# Unpacking TOML table into a typed dataclass with defaults
from dataclasses import dataclass
@dataclass(slots=True)
class VisionSettings:
    max_images_per_row: int = 6
    max_tokens: int = 1200
    image_detail: str = "auto"

cfg = VisionSettings(**{"max_tokens": 800})  # max_images_per_row stays 6
```

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `path: str | Path` to a `.toml` file, optional `base: Path | None`.
- **Outputs:** Validated `ClaimReviewConfig` dataclass instance.
- **Business Invariants Enforced Here:**
  - All 14 `REQUIRED_COLUMNS` must be present in `output_fields`.
  - No duplicate column names (case-insensitive).
  - `name`, `input_csv`, `user_history_csv`, `evidence_requirements_csv` are mandatory keys (`data[...]` raises `KeyError` if absent).
- **Allowed Enum Snapshot (`challenge/current/contract.toml`):**
  - `claim_object`: `car`, `laptop`, `package`
  - `claim_status`: `supported`, `contradicted`, `not_enough_information`
  - `severity`: `none`, `low`, `medium`, `high`, `unknown`
  - `issue_type`: `dent`, `scratch`, `crack`, `glass_shatter`, `broken_part`, `missing_part`, `torn_packaging`, `crushed_packaging`, `water_damage`, `stain`, `none`, `unknown`
  - `risk_flags`: `none`, `blurry_image`, `cropped_or_obstructed`, `low_light_or_glare`, `wrong_angle`, `wrong_object`, `wrong_object_part`, `damage_not_visible`, `claim_mismatch`, `possible_manipulation`, `non_original_image`, `text_instruction_present`, `user_history_risk`, `manual_review_required`
  - `object_part`: 27 allowed parts spanning car (11), laptop (9), package (7) + `unknown`.
- **Side Effects / Disk Writes:** Read-only file access (`read_text`).

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 12–66 (typed config dataclasses)
@dataclass(slots=True)
class MultimodalPromptPaths:
    system: str
    review: str
    verify: str = ""

@dataclass(slots=True)
class VisionSettings:
    max_images_per_row: int = 6
    max_tokens: int = 1200
    image_detail: str = "auto"

@dataclass(slots=True)
class ClaimReviewRuleSettings:
    history_claim_count_risk_threshold: int = 6
    history_last_90_days_risk_threshold: int = 3
    require_explicit_supporting_image_ids: bool = True

@dataclass(slots=True)
class ClaimReviewConfig:
    name: str
    summary: str
    input_csv: str
    expected_csv: str
    output_csv: str
    user_history_csv: str
    evidence_requirements_csv: str
    images_base_dir: str
    image_paths_column: str
    claim_text_column: str
    claim_object_column: str
    user_id_column: str
    identity_columns: list[str]
    set_columns: list[str]
    prompts: MultimodalPromptPaths
    vision: VisionSettings
    rules: ClaimReviewRuleSettings
    output_fields: list[OutputField]

    def output_header(self) -> list[str]:
        return [field.name for field in self.output_fields]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def find_field(self, name: str) -> OutputField | None:
        lowered = name.lower()
        for field in self.output_fields:
            if field.name.lower() == lowered:
                return field
        return None
```
Declares every contract section with `slots=True` for tight memory and typo safety, plus helpers to extract CSV headers, serialize for SHA-256 contract hashing, and look up fields case-insensitively.

```python
# Lines 69–132
REQUIRED_COLUMNS = {
    "user_id", "image_paths", "user_claim", "claim_object",
    "evidence_standard_met", "evidence_standard_met_reason",
    "risk_flags", "issue_type", "object_part", "claim_status",
    "claim_status_justification", "supporting_image_ids",
    "valid_image", "severity",
}

def _validate_config(config: ClaimReviewConfig) -> ClaimReviewConfig:
    header = config.output_header()
    lowered = [column.lower() for column in header]
    if len(lowered) != len(set(lowered)):
        raise ValueError("Duplicate output fields detected in claim-review config.")
    missing = [column for column in REQUIRED_COLUMNS if column not in header]
    if missing:
        raise ValueError(
            f"Missing required output fields: {', '.join(sorted(missing))}"
        )
    return config

def load_claim_review_config(
    path: str | Path,
    *,
    base: Path | None = None,
) -> ClaimReviewConfig:
    config_path = resolve_path(path, base)
    data = tomllib.loads(config_path.read_text(encoding="utf-8"))

    prompts = MultimodalPromptPaths(**data.get("prompts", {}))
    vision = VisionSettings(**data.get("vision", {}))
    rules = ClaimReviewRuleSettings(**data.get("rules", {}))
    output_fields = [OutputField(**item) for item in data.get("output_fields", [])]
    ...
    return _validate_config(config)
```
Loads TOML, instantiates nested dataclasses, and runs `_validate_config` before returning.

### Branch & Exception Matrix
| Line(s) | Condition / Exception | Trigger Input | Exact Action / Return |
| --- | --- | --- | --- |
| `60–65` | `field.name.lower() == lowered` | `find_field("Severity")` | Returns `OutputField` or `None` |
| `90–91` | `len(lowered) != len(set(lowered))` | Duplicate `risk_flags` & `RISK_FLAGS` | Raises `ValueError` |
| `92–96` | `if missing:` | Missing `severity` column | Raises `ValueError` listing sorted missing names |
| `108` | Unknown key in `[vision]` | Typo `max_token = 500` | Raises `TypeError` (strict dataclass init) |
| `113` | Missing `input_csv` | Incomplete TOML | Raises `KeyError` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (`challenge/current/contract.toml`)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `104` | `resolve_path("challenge/current/contract.toml", base)` | Absolute path to contract | Anchors relative path to repo root |
| 2 | `105` | `tomllib.loads(...)` | Nested dict with 14 `output_fields` | Native TOML parsing |
| 3 | `107–110` | Build `prompts`, `vision`, `rules`, `output_fields` | Typed dataclass instances | Catches key typos immediately |
| 4 | `132` | `_validate_config(config)` | Passes duplicate + 14-column check | Returns valid `ClaimReviewConfig` |

### Trace B — Failure Path (TOML Missing `severity`)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `110` | `[OutputField(**item) ...]` | 13 fields loaded | Missing `severity` |
| 2 | `92` | `missing = ["severity"]` | Non-empty list | Fails `REQUIRED_COLUMNS` check |
| 3 | `94–96` | `raise ValueError("Missing required output fields: severity")` | Startup aborted in `<1 ms` | Zero wasted API calls |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Pure read + parse; zero disk mutations.
- **Resource / Latency Profile:** Sub-millisecond TOML load and validation.
- **Security & Privacy Surface:** `tomllib` is data-only (no code execution like unsafe YAML `yaml.load`). **Subtle gap:** `_validate_config` checks column *presence*, not exact column *order*.

---

## Section 8: Rule, Math, or Prompt Anatomy
- `REQUIRED_COLUMNS` uses exact lowercase snake_case column names matching the dataset schema.
- `ClaimReviewRuleSettings` thresholds (`6` total past claims, `3` claims in last 90 days) define the contract's documented history risk gates.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `utils.resolve_path` (`Level 1.2`), `contracts.OutputField` (`Level 6.1`).
- **Forward Pointer Only:** Imported by `claim_review_pipeline.py` (`5.1`–`5.5`) and `test_claim_review_integration.py` (`7.5`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** TOML + stdlib `tomllib` + dataclasses vs Pydantic + YAML — zero extra dependencies and safe parsing; *rejected* YAML because it lacks stdlib support and has historical unsafe-load pitfalls.
- **Brutally Honest Code Audit:**
  1. `claim_review_config.py:92`: `missing = [c for c in REQUIRED_COLUMNS if c not in header]` is **case-sensitive**, while duplicate detection (line 89) is **case-insensitive** — minor inconsistency.
  2. `claim_review_config.py:27-30`: `ClaimReviewRuleSettings` stores `history_claim_count_risk_threshold=6` and `history_last_90_days_risk_threshold=3`, **but** `multimodal_helpers.py:173-180` currently hardcodes `6` and `3` instead of reading them from `config.rules`!
  3. `claim_review_config.py:107-110`: `MultimodalPromptPaths(**data.get("prompts", {}))` raises raw `TypeError` instead of a friendly `ValueError` if `system` or `review` is omitted.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why externalize enums into `contract.toml` instead of hardcoding them in prompts and Python?** → Single source of truth: prompt contracts, validator, and post-processing all read the exact same allowed values without drift.
  2. *Debugging:* **What happens if someone changes `history_claim_count_risk_threshold = 10` in `contract.toml` today?** → Good catch: `multimodal_helpers.history_risk_flags()` hardcodes `>= 6`, so the TOML change would be silently ignored until wired through.
  3. *Security:* **Why is `tomllib` safer than `yaml.load`?** → TOML is strictly a declarative configuration format with no arbitrary Python object deserialization tags.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Copy `contract.toml` to `/tmp/bad.toml`, delete the `[[output_fields]]` block for `severity`, and run `./venv/bin/python -c "from claim_orchestrator.claim_review_config import load_claim_review_config; load_claim_review_config('/tmp/bad.toml')"`. Confirm it raises `ValueError: Missing required output fields: severity`.
- **Rebuild-From-Scratch Target:** Rewrite `_validate_config()` so it checks duplicates, missing columns, AND enforces exact required column ordering.
- **Suggested Bonus Test:** Assert `load_claim_review_config` rejects duplicate `risk_flags` / `RISK_FLAGS` entries.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. How many columns are in `REQUIRED_COLUMNS`, and which two are semicolon-delimited sets?
   <details><summary>Reveal Answer</summary>14 columns; `risk_flags` and `supporting_image_ids`.</details>
2. Why does `load_claim_review_config` raise `ValueError` on missing columns at startup rather than at write time?
   <details><summary>Reveal Answer</summary>Fail-fast validation prevents wasting minutes and API quota before discovering an invalid output schema.</details>
3. Name one subtle bug between `ClaimReviewRuleSettings` and `multimodal_helpers.py`.
   <details><summary>Reveal Answer</summary>`ClaimReviewRuleSettings` defines thresholds `6` and `3`, but `history_risk_flags()` hardcodes `6` and `3` instead of accepting `config.rules`.</details>
4. Pitch `claim_review_config.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`claim_review_config.py` parses a TOML contract via stdlib `tomllib` into typed slotted dataclasses (`prompts`, `vision`, `rules`, `output_fields`) and fails fast if any of the 14 required columns is missing or duplicated.</details>

