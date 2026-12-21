# Level 3.1 — `multimodal_helpers.py`: Deterministic Enrichment & Risk Flags

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 3.1 — multimodal_helpers.py: Deterministic Enrichment & Risk Flags`
- **Strict Prerequisites:** `Level 1.2` (`utils.py`: `collapse_whitespace`), `Level 2.1` (`image_utils.py`: `split_image_paths`) — plus note `retrieval.tokenize(text)` (regex `[a-z0-9_]+` with light normalization, covered in full at `Level 6.3`).
- **Exact Source Scope:** `src/claim_orchestrator/multimodal_helpers.py` (Lines 1–197 — entire file)
  - Constants: `ISSUE_TYPE_KEYWORDS` (10 issue types), `OBJECT_PART_KEYWORDS` (`car`: 11, `laptop`: 9, `package`: 7)
  - Functions: `load_csv_rows`, `load_user_history_map`, `load_evidence_requirements`, `parse_claim_issue_type`, `parse_object_part`, `derive_issue_family`, `filter_relevant_requirements`, `normalize_risk_flags`, `supporting_image_ids`, `history_risk_flags`
- **Mastery Outcomes:**
  1. Trace how `user_claim` text maps deterministically to `issue_type_guess`, `object_part_guess`, and `issue_family`.
  2. Explain the top-5 requirement scoring formula (`+5` for issue family match + token overlap).
  3. Explain why `history_risk_flags()` emits `user_history_risk` for high-frequency claimants without automatically forcing `manual_review_required`.

---

## Section 2: Plain-English Mental Model & Business "Why"
Before you hand a messy insurance folder to a vision model, a sharp **intake clerk** puts sticky notes on the front:
- *"They're reporting a **crack** on the laptop **screen**."* (`parse_claim_issue_type`, `parse_object_part`)
- *"Here are the **top 5 evidence rules** that apply to screen cracks — don't bother reading the bumper rules."* (`filter_relevant_requirements`)
- *"Heads-up: this user filed 7 claims total, 3 in the last 90 days (`user_history_risk`). Use this as **context only** — trust the photos!"* (`history_risk_flags`)

**What breaks if `multimodal_helpers.py` is removed?**
Every vision call receives irrelevant evidence rules, bloated context tokens, inconsistent semicolon ordering (`b;a` vs `a;b`), and unparsed history counts.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Deterministic Keyword Ordering Matters:** Dictionaries in Python 3.7+ preserve insertion order. `ISSUE_TYPE_KEYWORDS` lists `"glass_shatter"` and `"crushed_packaging"` *before* generic `"crack"` or `"dent"` so specific multi-word phrases win first!
2. **Set Intersection Scoring:** `len(query_tokens & set(tokenize(requirement_text)))` computes exact lexical overlap in O(min(|Q|, |D|)) time — fast, explainable, zero embeddings needed.
3. **Deterministic Sort Tie-Breaking:** `scored.sort(key=lambda item: (-item[0], item[1].get("requirement_id", "")))` sorts highest score first, breaking ties deterministically by `requirement_id`.
4. **Canonical Set Normalization:** `sorted({part for part in parts if part and part.lower() != "none"})` guarantees `"b;a;a;none"` always becomes `"a;b"`.

```python
# Preserving order while deduplicating image IDs (then sorting)
ids = sorted(dict.fromkeys(Path(p).stem for p in ["a/img_2.jpg", "b/img_1.jpg", "c/img_2.jpg"]))
# -> ["img_1", "img_2"]
```

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** CSV paths (`user_history.csv`, `evidence_requirements.csv`), `user_claim` string, `claim_object` string, `history_row: dict[str, str] | None`, raw semicolon strings/lists.
- **Outputs:** Dict maps, enum guess strings (`"unknown"` when unmatched), top-5 matching requirement dicts, canonical semicolon-joined strings or `"none"`, sorted list of history risk flags.
- **Business Invariants Enforced Here:**
  - `normalize_risk_flags` strips `"none"` when other flags exist, deduplicates, sorts, and returns `"none"` if empty.
  - `filter_relevant_requirements` only keeps rows whose `claim_object` is `"all"` or matches `claim_object`, with `score > 0`, capped at 5 rows.
  - `history_risk_flags` never crashes on malformed integer counts (`except ValueError:` resets counts to `0`).
  - `history_risk_flags` only adds `manual_review_required` if explicitly present in `history_flags`.
- **Side Effects / Disk Writes:** Read-only CSV loading only; all parsing/scoring/normalization functions are pure.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 10–62 (keyword dictionaries)
ISSUE_TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "glass_shatter": ("shattered glass", "glass shattered", "shattered", "spiderweb crack"),
    "water_damage": ("water damage", "wet", "soaked", "liquid spill", "spill"),
    "crushed_packaging": ("crushed", "smashed box", "collapsed box", "flattened"),
    "torn_packaging": ("torn", "ripped", "opened seal", "split packaging"),
    "missing_part": ("missing", "fell off", "gone", "not there"),
    "broken_part": ("broken", "snapped", "detached", "hanging"),
    "crack": ("crack", "cracked"),
    "scratch": ("scratch", "scratched", "scuff"),
    "dent": ("dent", "dented", "ding"),
    "stain": ("stain", "stained", "mark", "discoloration"),
}
OBJECT_PART_KEYWORDS: dict[str, dict[str, tuple[str, ...]]] = {
    "car": { ... 11 parts ... },
    "laptop": { ... 9 parts ... },
    "package": { ... 7 parts ... },
}
```
Notice `"front_bumper"` precedes `"rear_bumper"`, `"glass_shatter"` precedes `"crack"` (so `"spiderweb crack"` matches `"glass_shatter"` instead of generic `"crack"`).

```python
# Lines 65–116 (CSV loaders, parsers & issue family mapper)
def load_csv_rows(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))

def load_user_history_map(path: str | Path) -> dict[str, dict[str, str]]:
    rows = load_csv_rows(path)
    return {row["user_id"]: row for row in rows if row.get("user_id")}

def parse_claim_issue_type(user_claim: str) -> str:
    text = user_claim.lower()
    for issue_type, keywords in ISSUE_TYPE_KEYWORDS.items():
        if any(keyword in text for keyword in keywords):
            return issue_type
    if "no damage" in text or "not damaged" in text:
        return "none"
    return "unknown"

def parse_object_part(claim_object: str, user_claim: str) -> str:
    object_keywords = OBJECT_PART_KEYWORDS.get(claim_object.lower(), {})
    text = user_claim.lower()
    for object_part, keywords in object_keywords.items():
        if any(keyword in text for keyword in keywords):
            return object_part
    return "unknown"
```
First-match keyword scans returning `"unknown"` if nothing matches.

```python
# Lines 119–147 (evidence requirement filter)
def filter_relevant_requirements(...) -> list[dict[str, str]]:
    family = derive_issue_family(issue_type)
    query_tokens = set(tokenize(f"{claim_object} {issue_type} {object_part} {claim_text}"))
    scored: list[tuple[int, dict[str, str]]] = []
    for row in requirements:
        applies_object = row.get("claim_object", "").strip().lower()
        if applies_object not in {"all", claim_object.lower()}:
            continue
        requirement_text = collapse_whitespace(
            f"{row.get('applies_to', '')} {row.get('minimum_image_evidence', '')}"
        )
        score = 0
        if family != "general" and family in requirement_text.lower():
            score += 5
        score += len(query_tokens & set(tokenize(requirement_text)))
        scored.append((score, row))
    scored.sort(key=lambda item: (-item[0], item[1].get("requirement_id", "")))
    return [row for score, row in scored if score > 0][:5]
```
Scores eligible requirement rows with `+5` family bonus + lexical token overlap, deterministically sorts descending by score then ascending by `requirement_id`, and returns top 5 positive matches.

```python
# Lines 150–197 (normalization & history risk flags)
def normalize_risk_flags(raw_flags: str | list[str]) -> str:
    if isinstance(raw_flags, str):
        parts = [part.strip() for part in raw_flags.split(";") if part.strip()]
    else:
        parts = [str(part).strip() for part in raw_flags if str(part).strip()]
    unique = sorted({part for part in parts if part and part.lower() != "none"})
    return ";".join(unique) if unique else "none"

def supporting_image_ids(raw_value: str) -> str:
    image_ids = sorted(dict.fromkeys(Path(path).stem for path in split_image_paths(raw_value)))
    return ";".join(image_ids) if image_ids else "none"

def history_risk_flags(history_row: dict[str, str] | None) -> list[str]:
    if not history_row:
        return []
    flags: list[str] = []
    try:
        past_claim_count = int(history_row.get("past_claim_count", "0") or "0")
        recent_claim_count = int(history_row.get("last_90_days_claim_count", "0") or "0")
        manual_review_claim = int(history_row.get("manual_review_claim", "0") or "0")
        rejected_claim = int(history_row.get("rejected_claim", "0") or "0")
    except ValueError:
        past_claim_count = recent_claim_count = manual_review_claim = rejected_claim = 0
    if (past_claim_count >= 6 or recent_claim_count >= 3
            or manual_review_claim >= 2 or rejected_claim >= 2):
        flags.append("user_history_risk")
    raw_history_flags = [
        part.strip().lower()
        for part in history_row.get("history_flags", "").split(";")
        if part.strip() and part.strip().lower() != "none"
    ]
    if "user_history_risk" in raw_history_flags:
        flags.append("user_history_risk")
    if "manual_review_required" in raw_history_flags:
        flags.append("manual_review_required")
    return sorted(dict.fromkeys(flags))
```

### Branch & Exception Matrix
| Line(s) | Condition / Exception | Trigger Input | Exact Action / Return |
| --- | --- | --- | --- |
| `81–84` | Keyword match / `"no damage"` / default | `"spiderweb crack"` | Returns `"glass_shatter"` |
| `131–132` | `applies_object not in {"all", claim_object}` | `car` rule on `laptop` claim | Skips rule |
| `138–139` | `family != "general" and family in req_text` | `"dent or scratch"` | Adds `+5` bonus score |
| `151–154` | `isinstance(raw_flags, str)` vs `list` | `"a;b;none"` | Splits or iterates, strips `"none"` |
| `165–166` | `not history_row` | New user not in CSV | Returns `[]` |
| `175–179` | `except ValueError:` | Non-numeric `"N/A"` count | Resets all 4 counts to `0` |
| `181–186` | `past>=6 or recent>=3 or manual>=2 or rejected>=2` | High-frequency user | Appends `"user_history_risk"` |
| `193–196` | Explicit flags in `history_flags` | `"manual_review_required"` | Preserves exact flag(s), deduped & sorted |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (Car Front Bumper Scratch + Clean History)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `80–82` | `parse_claim_issue_type("My front bumper is scratched")` | `"scratch"` | Matches `"scratch"` |
| 2 | `89–94` | `parse_object_part("car", "My front bumper is scratched")` | `"front_bumper"` | Matches `"front bumper"` |
| 3 | `98–100` | `derive_issue_family("scratch")` | `"dent or scratch"` | Groups related requirements |
| 4 | `138–146` | `filter_relevant_requirements(...)` | Top 5 car/all rules | `+5` family bonus puts dent/scratch rules first |
| 5 | `181–197` | `history_risk_flags({"past_claim_count": "1", "history_flags": "none"})` | `[]` | Below thresholds, `"none"` ignored |

### Trace B — Adversarial / Substring Collision Path
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `80–82` | `parse_claim_issue_type("The watermark is visible, no dent")` | `"water_damage"`? No — `"wet"` not matched; `"mark"` matches **`"stain"`**! | Substring `"mark"` inside `"watermark"` causes false positive |
| 2 | `175–179` | `history_risk_flags({"past_claim_count": "seven", "last_90_days_claim_count": "3"})` | `[]` (resets ALL 4 counts!) | Single `ValueError` in `try` resets all other valid numeric fields too |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Pure reads/transforms; zero writes.
- **Resource / Latency Profile:** Sub-millisecond per row on 11 requirement rows and 47 history rows.
- **Security & Privacy Surface:** No code execution or path traversal risks (callers supply paths). `history_risk_flags` prevents numeric injection crashes via `except ValueError:`.

---

## Section 8: Rule, Math, or Prompt Anatomy
- **Scoring formula:** `score = (5 if family != "general" and family in req_text else 0) + |query_tokens ∩ req_tokens|`. The `+5` ensures the right issue family outranks incidental keyword overlap (e.g., `"photo"` or `"visible"`).
- **Risk thresholds:** `past >= 6`, `last_90_days >= 3`, `manual_review >= 2`, `rejected >= 2`.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** `image_utils.split_image_paths` (`2.1`), `utils.collapse_whitespace` (`1.2`), `retrieval.tokenize` (`6.3`).
- **Forward Pointer Only:** Imported by `claim_review_pipeline.py` (`5.2`, `5.3`, `5.5`) and tested in `test_multimodal_helpers.py` (`7.3`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Pure keyword/token scoring vs LLM-based requirement extraction — saves an entire LLM call per row, deterministic and instant; *rejected* second LLM call to stay free-tier friendly.
- **Brutally Honest Code Audit:**
  1. `multimodal_helpers.py:82`: Plain substring matching (`"mark" in text`, `"ding" in text`, `"wet" in text`) creates false positives on words like `"loading"`, `"between"`, `"remark"`, `"watermark"` — word-boundary regex `\b...\b` would be much cleaner.
  2. `multimodal_helpers.py:169-179`: Parsing all 4 `int()` fields inside one `try/except ValueError` means one bad field resets the other 3 valid counts to `0`!
  3. `multimodal_helpers.py:182-183`: Hardcodes `>= 6` and `>= 3` instead of accepting `ClaimReviewRuleSettings` from `claim_review_config.py`.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Architecture:* **Why use deterministic parsing before calling a vision model?** → It filters the prompt down to the top-5 relevant rules, provides an explicit hint (`claim_parse`), and gives a safe fallback if the model fails.
  2. *Debugging:* **Why does `"The screen has a watermark"` risk matching `"stain"`?** → `"mark"` is checked via substring `in` rather than regex word boundary `\bmark\b`.
  3. *Design:* **Why doesn't `history_risk_flags()` emit `manual_review_required` for `past_claim_count=7`?** → Per domain policy, user history is *risk context only* — it must not override clear visual evidence or force manual review unless explicitly flagged.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -c "from claim_orchestrator.multimodal_helpers import parse_claim_issue_type; print(parse_claim_issue_type('There is a trademark on the box'))"`. Watch it return `"stain"`!
- **Rebuild-From-Scratch Target:** Rewrite `history_risk_flags(history_row, *, past_threshold=6, recent_threshold=3)` with per-field safe int parsing so one malformed field doesn't zero out the others.
- **Suggested Bonus Test:** Test `history_risk_flags` when `past_claim_count="bad"` and `last_90_days_claim_count="4"`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why is `"glass_shatter"` placed before `"crack"` in `ISSUE_TYPE_KEYWORDS`?
   <details><summary>Reveal Answer</summary>First-match wins, so `"spiderweb crack"` must match the more specific `"glass_shatter"` before generic `"crack"`.</details>
2. What score bonus does a matching `issue_family` receive in `filter_relevant_requirements`?
   <details><summary>Reveal Answer</summary>`+5`, ensuring family relevance beats incidental token overlap.</details>
3. What does `normalize_risk_flags(["none", "blurry_image", "none"])` return?
   <details><summary>Reveal Answer</summary>`"blurry_image"` — `"none"` is stripped whenever any real flag is present.</details>
4. Pitch `multimodal_helpers.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`multimodal_helpers.py` runs deterministic pre-LLM enrichment: keyword-based issue/part parsing, top-5 `evidence_requirements.csv` scoring, canonical semicolon set normalization, and safe `user_history.csv` risk-flag derivation.</details>

