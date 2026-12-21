# Level 6.3 — `retrieval.py`: Stdlib BM25-Like Lexical Index

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 6.3 — retrieval.py: Stdlib BM25-Like Lexical Index`
- **Strict Prerequisites:** `Level 6.1` (`contracts.py`)
- **Exact Source Scope:** `src/claim_orchestrator/retrieval.py` (Lines 1–100 — entire file)
  - Constants: `_TOKEN_RE`, `_NORMALIZE_MAP`
  - Functions: `_normalize_token`, `tokenize`
  - Dataclass/Class: `LexicalIndex` (`build`, `search`)
- **Mastery Outcomes:**
  1. Write the exact Okapi BM25 formula implemented in lines 81–87 (`k1=1.5`, `b=0.75`).
  2. Explain why `idf = log(((N - df + 0.5) / (df + 0.5)) + 1.0)` never goes negative.
  3. Explain why `tokenize` is also imported by `multimodal_helpers.py` (`Level 3.1`).

---

## Section 2: Plain-English Mental Model & Business "Why"
For small, keyword-heavy policy corpora (like refund/shipping/access docs), **BM25 lexical search** beats black-box vector embeddings on transparency, zero cost, zero latency, and exact keyword recall (`"charged twice"` → `"duplicate"` `"charge"`).

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Okapi BM25 Term Saturation:** Repeating `"refund"` 50 times in a doc doesn't make it 50× more relevant — `k1 = 1.5` gives diminishing returns.
2. **Document Length Normalization:** `b = 0.75` penalizes very long documents so concise, focused chunks aren't buried.
3. **Lucene-Style Non-Negative IDF:** Adding `+ 1.0` inside `log(...)` guarantees IDF is always `>= 0` even for terms appearing in >50% of chunks!
4. **Domain Synonym Folding (`_NORMALIZE_MAP`):** Maps `"twice"` → `"duplicate"`, `"parcel"` → `"package"`, `"charged/charges/charging"` → `"charge"`.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** `chunks: list[Chunk]` (`build`), `query: str, top_k=5, min_score=0.0` (`search`).
- **Outputs:** `LexicalIndex` instance; sorted `list[RetrievalHit]` (at most `top_k`, each with `score >= min_score`).
- **Side Effects:** Pure in-memory index; zero disk/network calls.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **Lines 10–32 (`tokenize`):** Lowercases, extracts `[a-z0-9_]+`, applies `_NORMALIZE_MAP`, then strips trailing plural `s` when `len > 4` and not ending in `"ss"` (`"access"` stays `"access"`!).
- **Lines 35–60 (`LexicalIndex.build`):** Indexes `f"{chunk.title} {chunk.source_path} {chunk.text}"` per chunk, counts `term_frequencies` & `document_frequency`, computes `average_length` (default `1.0` if empty).
- **Lines 62–100 (`LexicalIndex.search`):** Returns `[]` on empty query tokens; computes BM25 with `k1=1.5`, `b=0.75`, rounds score to 6 decimals, sorts `(-hit.score, hit.source_path, hit.chunk_id)`.

| Line(s) | Condition | Trigger | Exact Action |
| --- | --- | --- | --- |
| `24–25` | `token in _NORMALIZE_MAP` | `"twice"` | Returns `"duplicate"` |
| `26–27` | `endswith("s") and len > 4 and not endswith("ss")` | `"delays"` vs `"access"` | `"delay"` vs `"access"` |
| `54` | Empty `chunks` | `[]` | `average_length = 1.0` (no div-by-0) |
| `66–67` | `not query_tokens` | `"!!!"` | Returns `[]` |
| `88` | `if score >= min_score` | Weak/0 match | Filters low-confidence hits |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** Query `"I was charged twice"` → tokens `["i","was","charge","duplicate"]` → hits `billing_refunds.md` first with highest BM25 score.
- **Trace B (Edge Path):** Query `"???"` → `query_tokens = []` → line 67 returns `[]` immediately.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Pure in-memory stdlib math; O(|chunks| × |query_terms|) per search — microseconds for <1,000 chunks. Zero security surface.

---

## Section 8: Rule, Math, or Prompt Anatomy
$$\text{score}(q, d) = \sum_{t \in q} \text{q\_freq}(t) \cdot \ln\!\left(\frac{N - df(t) + 0.5}{df(t) + 0.5} + 1\right) \cdot \frac{tf \cdot (k_1 + 1)}{tf + k_1 \cdot \left(1 - b + b \cdot \frac{|d|}{\text{avgdl}}\right)}$$

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported:** `contracts.{Chunk, RetrievalHit}` (`6.1`).
- **Forward Pointer:** `tokenize` imported by `multimodal_helpers.py` (`3.1`) & `rules.py` (`6.4`); `LexicalIndex` imported by `pipeline.py` (`6.10`, `6.11`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Stdlib BM25 vs vector embeddings — zero API cost, exact keyword match, fully explainable scores; *rejected* embeddings until lexical retrieval proves insufficient.
- **Brutally Honest Code Audit:**
  1. `retrieval.py:88`: Default `min_score=0.0` includes zero-score unrelated chunks because `0.0 >= 0.0` is `True`! (Callers must pass a positive `min_score` in `contract.toml`.)
  2. `retrieval.py:26`: Naive plural stripping turns `"status"` → `"statu"` and `"analysis"` → `"analysi"`.
- **3 MNC Interview Questions:**
  1. *Search/ML:* **Why start with BM25 instead of RAG embeddings?** → Small keyword-heavy policy corpora favor exact lexical precision, deterministic scores, and zero infrastructure overhead.
  2. *Math:* **Why does adding `+ 1.0` inside `log(...)` matter in BM25?** → Standard IDF turns negative when `df > N/2`, which would penalize documents for matching common query words.
  3. *Debugging:* **What happens when `search()` runs with `min_score=0.0` on a corpus with 100 unrelated chunks?** → Unrelated chunks with `score=0.0` pass `score >= 0.0` and fill `top_k`!

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_retrieval.py -v`.
- **Rebuild-From-Scratch Target:** Rewrite `LexicalIndex.search()` with `k1=1.5, b=0.75` from memory.
- **Suggested Bonus Test:** Verify `"status"` vs `"access"` tokenization and `search(..., min_score=0.01)` excludes zero-score chunks.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. Why does `_normalize_token` check `not token.endswith("ss")`?
   <details><summary>Reveal Answer</summary>So words like `"access"` or `"address"` are not mangled into `"acces"` / `"addres"`.</details>
2. What are the BM25 defaults for `k1` and `b` in `retrieval.py`?
   <details><summary>Reveal Answer</summary>`k1 = 1.5` and `b = 0.75` (lines 70–71).</details>
3. Why does `LexicalIndex.build` include `chunk.title` and `chunk.source_path` in the indexed tokens?
   <details><summary>Reveal Answer</summary>Filenames and headings (like `billing_refunds.md`) carry high topical signal for routing queries.</details>
4. Pitch `retrieval.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`retrieval.py` is a 100-line stdlib Okapi BM25 lexical index (`k1=1.5, b=0.75`, non-negative Lucene IDF) with domain synonym folding and deterministic tie-breaking.</details>

