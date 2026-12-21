# Level 7.3 — Unit Tests: Image Utils, Path Security & Multimodal Helpers

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 7.3 — Unit Tests: Image Utils, Path Security & Multimodal Helpers`
- **Strict Prerequisites:** `Level 2.1`, `Level 3.1`
- **Exact Source Scope:**
  - `tests/test_image_utils.py` (Lines 1–43 — 3 tests)
  - `tests/test_security_and_image_utils.py` (Lines 1–67 — 4 tests)
  - `tests/test_multimodal_helpers.py` (Lines 1–71 — 5 tests)
- **Mastery Outcomes:**
  1. Explain how every path-traversal, symlink-escape, empty-file, and oversized-file test exercises a distinct guard in `image_utils.py`.
  2. Explain why `test_history_risk_flags` asserts `["user_history_risk"]` (without forcing `manual_review_required`).

---

## Section 2: Plain-English Mental Model & Business "Why"
These 12 fast offline unit tests are the **crash-test dummies** for intake safety and deterministic parsing — running in milliseconds with zero API keys.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
- **`unittest.mock.patch` on module constant:** Patching `MAX_IMAGE_FILE_BYTES = 10` tests the 25 MB limit without writing a real 26 MB file to disk!
- **Symlink escape fixture:** Creating two sibling `TemporaryDirectory()` folders and symlinking across them proves `resolve_safe_image_path` defeats real OS symlinks.

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- Pure temp-dir tests; zero repo mutations, zero network calls.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix
- **`test_image_utils.py`:** `test_split_image_paths`, `test_image_id_helpers`, `test_openai_compatible_image_content` (asserts `[text(prompt), text("Image ID: sample"), image_url(data:image/jpeg;base64,)]`).
- **`test_security_and_image_utils.py`:** `test_rejects_path_traversal` (`../`, `images/../../`, Windows `..\\`), `test_rejects_absolute_url_null_and_bad_extension`, `test_resolve_safe_image_path_blocks_symlink_escape`, `test_validate_image_file_rejects_empty_and_oversized` (also verifies PNG magic-byte MIME detection!).
- **`test_multimodal_helpers.py`:** `test_issue_and_object_part_parsing`, `test_risk_flag_normalization`, `test_history_risk_flags`, `test_history_explicit_manual_review_flag_preserved`, `test_history_none_flag_emits_no_risk`.

| Test File | Test Count | Primary Guard Verified |
| --- | --- | --- |
| `test_image_utils.py` | 3 | Path split, stem ID, Image-ID-anchored OpenAI payload |
| `test_security_and_image_utils.py` | 4 | Traversal, URL/null/ext, symlink escape, 0B/25MB/MIME |
| `test_multimodal_helpers.py` | 5 | Issue/part parse, set normalization, history risk policy |

---

## Section 6: Dual Concrete Dry-Run Trace Tables
- **Trace A (Happy Path):** `valid.png` magic bytes `\x89PNG\r\n\x1a\n` → `guess_mime_type` returns `"image/png"`.
- **Trace B (Adversarial):** `patch("...MAX_IMAGE_FILE_BYTES", 10)` on 72-byte PNG → raises `ImageValidationError`.

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- Runs in `<0.02s` total; cleans up every temp dir automatically.

---

## Section 8: Rule, Math, or Prompt Anatomy
- Subtests/loops use `msg=bad` in `assertRaises` so failures print the exact rejected attack string.

---

## Section 9: Dependency & Call-Graph Map
- Tests `image_utils` (`2.1`) and `multimodal_helpers` (`3.1`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Stdlib `unittest` matches zero-dep repo ethos without requiring `pytest`.
- **Brutally Honest Code Audit:** `test_image_utils.py` does not yet test AVIF→JPEG conversion or `>2 MB` LANCZOS downscaling directly.
- **3 MNC Interview Questions:**
  1. *Testing:* **How do you test a 25 MB upload limit without creating a 26 MB fixture?** → `unittest.mock.patch` the threshold constant to a tiny value (e.g. `10` bytes).
  2. *Security:* **Why test symlink escapes with two `TemporaryDirectory()` instances?** → Verifies real kernel `resolve()` behavior instead of mocking filesystem calls.
  3. *Policy:* **Why did `test_history_risk_flags` drop the old `manual_review_required` assertion?** → To align with the domain policy that history adds risk context only unless explicitly flagged.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_image_utils.py tests/test_security_and_image_utils.py tests/test_multimodal_helpers.py -v`.
- **Rebuild-From-Scratch Target:** Add a test for `normalize_image_for_api` resizing a synthetic `2000×2000` image when `RESIZE_THRESHOLD_BYTES` is patched to `10`.
- **Suggested Bonus Test:** Verify extensionless path `"images/no_ext"` behavior (documenting the audit finding in Level 2.1).

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. How does `test_validate_image_file_rejects_empty_and_oversized` test the 25 MB limit instantly?
   <details><summary>Reveal Answer</summary>It patches `claim_orchestrator.image_utils.MAX_IMAGE_FILE_BYTES` to `10` bytes.</details>
2. What index holds `image_url` inside `build_openai_compatible_image_content` output?
   <details><summary>Reveal Answer</summary>Index `2` (index `0` is prompt text; index `1` is the `"Image ID: sample..."` anchor text).</details>
3. What does `test_history_none_flag_emits_no_risk` assert?
   <details><summary>Reveal Answer</summary>`flags == []` when counts are low and `history_flags == "none"`.</details>
4. Pitch this test group in 30 seconds.
   <details><summary>Reveal Answer</summary>Twelve fast offline unit tests verify image payload anchoring, magic-byte MIME detection, traversal/symlink/URL/null/size defenses, keyword parsing, set normalization, and user-history risk policy.</details>

