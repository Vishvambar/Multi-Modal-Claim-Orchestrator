# Level 2.1 — `image_utils.py`: Path Security, Magic-Byte MIME & Image Normalization

## Section 1: Level Header, Prerequisite Gate & Exact Scope
- **Level ID & Title:** `Level 2.1 — image_utils.py: Path Security, Magic-Byte MIME & Image Normalization`
- **Strict Prerequisites:** `Level 1.1`, `Level 1.2`
- **Exact Source Scope:** `src/claim_orchestrator/image_utils.py` (Lines 1–192 — entire file)
  - Constants: `SUPPORTED_API_MIME_TYPES`, `ALLOWED_IMAGE_EXTENSIONS`, `MAX_IMAGE_FILE_BYTES`, `RESIZE_THRESHOLD_BYTES`
  - Exception: `ImageValidationError(ValueError)`
  - Functions: `split_image_paths`, `image_id_from_path`, `image_ids_from_raw`, `validate_relative_image_path`, `resolve_safe_image_path`, `_magic_mime_type`, `guess_mime_type`, `validate_image_file`, `normalize_image_for_api`, `image_to_data_url`, `build_openai_compatible_image_content`
- **Mastery Outcomes:**
  1. Trace how `validate_relative_image_path` + `resolve_safe_image_path` stop `../`, null bytes, remote URLs, and symlink escapes.
  2. Explain why `_magic_mime_type` reads the first 16 bytes instead of trusting a `.jpg` extension (catching AVIF-in-JPEG).
  3. Explain why `RESIZE_THRESHOLD_BYTES = 2 MB` and `MAX_IMAGE_FILE_BYTES = 25 MB` serve different engineering purposes.

---

## Section 2: Plain-English Mental Model & Business "Why"
`image_utils.py` is the **airport security scanner and luggage sizer** for claim photos:
- **Security scanner:** Rejects suspicious paths (`../../etc/passwd`, symlinks pointing outside `images/`, `file://` or `https://` URLs, `.py` scripts, 0-byte files, >25 MB bombs).
- **X-ray check:** Looks *inside* the first 16 bytes of the file (`\xff\xd8\xff` = JPEG, `ftypavif` = AVIF) so a mislabeled AVIF file wearing a `.jpg` sticker doesn't crash a vision API.
- **Luggage sizer:** Any photo over 2 MB is resized to fit inside `1024×1024` via LANCZOS and cached deterministically under `.orchestrate_image_cache/` so the **original raw photo is never modified**.

**What breaks if `image_utils.py` is missing or weak?**
- Path traversal leaks arbitrary host files (like `.env` or `/etc/passwd`) base64-encoded straight to third-party LLM APIs!
- High-resolution photos trigger `413 Request Entity Too Large` crashes across providers.
- Mislabeled AVIF bytes trigger `400 Invalid Image` rejections.

---

## Section 3: First-Principles Concept, Python Idioms & Domain Primer
1. **Path Traversal & Symlink Escape (`resolve()` + `is_relative_to()`):**
   - Checking only `".." in path` is **not enough** — a symlink `images/link.jpg -> /etc/passwd` has no `..` in its string name! Calling `.resolve()` on both `base_dir` and the candidate follows symlinks, then `candidate.is_relative_to(resolved_base)` guarantees containment.
2. **Magic Bytes (File Signatures):** Every binary format begins with a fixed byte header:
   - JPEG: `FF D8 FF`
   - PNG: `89 50 4E 47 0D 0A 1A 0A`
   - GIF: `GIF87a` / `GIF89a`
   - WebP: `RIFF....WEBP` (bytes `0:4` and `8:12`)
   - AVIF: `ftypavif` or `ftypavis` inside bytes `0:16`
3. **Pillow `thumbnail((1024, 1024), LANCZOS)`:** Preserves aspect ratio (never stretches a wide bumper photo into a square) and uses Lanczos windowed sinc resampling — sharp edges for cracks/scratches.
4. **Content-Addressed Caching:** Cache filenames embed the first 16 hex chars of the file's SHA-256 (`{stem}-{digest}-resized.jpg`), so replacing a photo invalidates the cache automatically.

```python
# Why resolve() + is_relative_to() catches symlinks
from pathlib import Path
base = Path("/app/dataset").resolve()
cand = (base / "link.jpg").resolve()  # follows symlink -> /etc/passwd
assert not cand.is_relative_to(base)   # BLOCKED!
```

---

## Section 4: Exact Data Contracts, Invariants & Side Effects
- **Inputs:** Semicolon-delimited `image_paths` strings, `base_dir: Path`, image files on disk, `ORCH_IMAGE_DETAIL` env var.
- **Outputs:** Validated relative path `str`, safe resolved `Path`, MIME string, cached normalized JPEG `Path`, base64 `data:` URL, or OpenAI-compatible `content` list (`[text, text(Image ID), image_url, ...]`).
- **Business Invariants Enforced Here:**
  - Original image files are **never** mutated or overwritten.
  - Resolved paths must lie strictly inside `base_dir`.
  - Files must exist, be non-empty, and be `<= 25 MB`.
  - `image_detail` is clamped to `{"low", "high", "auto"}` (default `"auto"`).
- **Side Effects / Disk Writes:** Only `normalize_image_for_api()` writes converted/resized JPEGs under `<image_dir>/.orchestrate_image_cache/`. All other functions are read-only or pure.

---

## Section 5: Exhaustive Block-by-Block Code Walkthrough + Branch Matrix

```python
# Lines 9–29
SUPPORTED_API_MIME_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif"}
MAX_IMAGE_FILE_BYTES = 25 * 1024 * 1024  # 25 MB hard safety cap
RESIZE_THRESHOLD_BYTES = 2 * 1024 * 1024  # 2 MB API payload downscale threshold

class ImageValidationError(ValueError):
    """Raised when an image path or file violates safety/format constraints."""

def split_image_paths(raw_value: str) -> list[str]:
    return [part.strip() for part in raw_value.split(";") if part.strip()]

def image_id_from_path(path_like: str | Path) -> str:
    return Path(path_like).stem

def image_ids_from_raw(raw_value: str) -> list[str]:
    return [image_id_from_path(path) for path in split_image_paths(raw_value)]
```
Defines constants, typed validation exception, and ID helpers (`images/test/case_001/img_1.jpg` → `"img_1"`).

```python
# Lines 32–64
def validate_relative_image_path(raw_path: str) -> str:
    cleaned = raw_path.strip()
    if not cleaned:
        raise ImageValidationError("Image path is empty.")
    if "\x00" in cleaned:
        raise ImageValidationError("Image path contains a null byte.")
    if "://" in cleaned:
        raise ImageValidationError(f"Remote URL image paths are not allowed: {cleaned}")
    normalized = cleaned.replace("\\", "/")
    posix = PurePosixPath(normalized)
    if posix.is_absolute() or Path(cleaned).is_absolute():
        raise ImageValidationError(f"Absolute image paths are not allowed: {cleaned}")
    if ".." in posix.parts:
        raise ImageValidationError(f"Path traversal detected in image path: {cleaned}")
    suffix = posix.suffix.lower()
    if suffix and suffix not in ALLOWED_IMAGE_EXTENSIONS:
        raise ImageValidationError(
            f"Unsupported image extension '{suffix}' in path: {cleaned}"
        )
    return str(posix)

def resolve_safe_image_path(raw_path: str, base_dir: Path) -> Path:
    safe_rel = validate_relative_image_path(raw_path)
    resolved_base = base_dir.resolve()
    candidate = (resolved_base / safe_rel).resolve()
    if not candidate.is_relative_to(resolved_base):
        raise ImageValidationError(
            f"Resolved image path escapes base directory: {raw_path}"
        )
    return candidate
```
Two-stage defense: lexical validation rejects traversal, null bytes, URLs, Windows backslashes, absolute paths, and bad extensions; canonical `resolve()` + `is_relative_to()` defeats symlinks.

```python
# Lines 67–102
def _magic_mime_type(path: Path) -> str | None:
    with path.open("rb") as handle:
        magic = handle.read(16)
    if magic.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if magic.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if magic.startswith(b"GIF87a") or magic.startswith(b"GIF89a"):
        return "image/gif"
    if magic.startswith(b"RIFF") and magic[8:12] == b"WEBP":
        return "image/webp"
    if b"ftypavif" in magic or b"ftypavis" in magic:
        return "image/avif"
    return None

def guess_mime_type(path_like: str | Path) -> str:
    path = Path(path_like)
    if path.exists():
        detected = _magic_mime_type(path)
        if detected:
            return detected
    return mimetypes.guess_type(str(path))[0] or "image/jpeg"

def validate_image_file(path_like: str | Path) -> None:
    path = Path(path_like)
    if not path.exists() or not path.is_file():
        raise ImageValidationError(f"Image file does not exist: {path}")
    file_size = path.stat().st_size
    if file_size <= 0:
        raise ImageValidationError(f"Image file is empty: {path}")
    if file_size > MAX_IMAGE_FILE_BYTES:
        raise ImageValidationError(
            f"Image file exceeds {MAX_IMAGE_FILE_BYTES} bytes limit: {path} ({file_size} bytes)"
        )
```
Reads only 16 bytes for magic-byte sniffing, falls back to extension/default, and enforces existence + non-empty + 25 MB cap.

```python
# Lines 105–155
def normalize_image_for_api(path_like: str | Path) -> Path:
    path = Path(path_like)
    validate_image_file(path)

    mime = guess_mime_type(path)
    file_size = path.stat().st_size
    needs_resize = file_size > RESIZE_THRESHOLD_BYTES

    if mime in SUPPORTED_API_MIME_TYPES and not needs_resize:
        return path

    cache_dir = path.parent / ".orchestrate_image_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]

    filename = (
        f"{path.stem}-{digest}-resized.jpg"
        if needs_resize
        else f"{path.stem}-{digest}.jpg"
    )
    converted = cache_dir / filename
    if converted.exists():
        return converted

    try:
        import pillow_avif  # noqa: F401
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(...) from exc

    try:
        with Image.open(path) as image:
            image = image.convert("RGB")
            if needs_resize:
                image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            quality = 85 if needs_resize else 92
            image.save(converted, format="JPEG", quality=quality, optimize=True)
    except Exception as exc:
        raise ImageValidationError(f"Failed to decode or convert image {path}: {exc}") from exc

    return converted
```
Fast-paths already-valid sub-2MB images untouched; otherwise converts/downscales into content-hashed JPEG cache, lazily importing Pillow so offline/text-only paths stay lightweight.

```python
# Lines 158–192
def image_to_data_url(path_like: str | Path) -> str:
    path = normalize_image_for_api(path_like)
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{guess_mime_type(path)};base64,{encoded}"

def build_openai_compatible_image_content(
    prompt_text: str,
    image_paths: list[str | Path],
    *,
    image_detail: str | None = None,
) -> list[dict[str, object]]:
    detail = (image_detail or os.getenv("ORCH_IMAGE_DETAIL", "auto")).strip().lower()
    if detail not in {"low", "high", "auto"}:
        detail = "auto"

    content: list[dict[str, object]] = [{"type": "text", "text": prompt_text}]
    for image_path in image_paths:
        image_id = image_id_from_path(image_path)
        content.append(
            {
                "type": "text",
                "text": f"Image ID: {image_id}. Use this exact ID when this image supports the decision.",
            }
        )
        image_url: dict[str, object] = {
            "url": image_to_data_url(image_path),
            "detail": detail,
        }
        content.append({"type": "image_url", "image_url": image_url})
    return content
```
Interleaves explicit `"Image ID: <stem>"` text anchors right before every base64 `image_url` block so multimodal LLMs accurately map defects to `img_1`, `img_2`, etc.

### Branch & Exception Matrix
| Line(s) | Condition / Exception | Trigger Input | Exact Action / Return |
| --- | --- | --- | --- |
| `34–50` | Empty / `\x00` / `://` / abs / `..` / bad ext | `"../../etc/passwd"` | Raises `ImageValidationError` |
| `59–62` | `not candidate.is_relative_to(resolved_base)` | Symlink escaping `base_dir` | Raises `ImageValidationError` |
| `70–80` | Magic byte prefixes | AVIF-in-JPEG file | Returns `"image/avif"` |
| `94–101` | Missing / 0-byte / >25 MB | Empty file or 30 MB image | Raises `ImageValidationError` |
| `113–114` | Supported MIME & `<= 2 MB` | Normal 400 KB JPEG | Returns original `path` untouched |
| `127–128` | `converted.exists()` | Second run on same AVIF | Returns cached JPEG immediately |
| `130–137` | `ImportError` | Pillow missing | Raises `RuntimeError` |
| `149–150` | Decode/save failure | Corrupt JPEG bytes | Wraps as `ImageValidationError` |
| `170–171` | Invalid `image_detail` | `"ultra"` | Clamps to `"auto"` |

---

## Section 6: Dual Concrete Dry-Run Trace Tables

### Trace A — Happy Path (3.5 MB AVIF-in-JPEG Bumper Photo)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `55–63` | `resolve_safe_image_path("images/test/c1/img_1.jpg", base)` | Safe `Path` inside `base` | Passes lexical + symlink checks |
| 2 | `107` | `validate_image_file(path)` | Passes (`3.5 MB <= 25 MB`) | Hard safety cap OK |
| 3 | `109–111` | `mime="image/avif"`, `needs_resize=True` | Fast-path skipped | Needs format conversion + resize |
| 4 | `139–147` | `convert("RGB")`, `thumbnail((1024,1024), LANCZOS)`, `save(q=85)` | Cached `img_1-<hash>-resized.jpg` | Sub-2 MB API-safe JPEG |
| 5 | `161` | `base64.b64encode(...)` | `data:image/jpeg;base64,...` | Ready for vision API |

### Trace B — Adversarial Path (Symlink Escape `link.jpg -> /outside/escape.jpg`)
| Step | Line(s) | Expression | State After | Why |
| --- | --- | --- | --- | --- |
| 1 | `56` | `validate_relative_image_path("link.jpg")` | Returns `"link.jpg"` | Looks innocent lexically! |
| 2 | `57–58` | `candidate = (base / "link.jpg").resolve()` | `Path("/outside/escape.jpg")` | `resolve()` follows symlink |
| 3 | `59–62` | `not candidate.is_relative_to(resolved_base)` | Raises `ImageValidationError` | Escape blocked before reading bytes |

---

## Section 7: Crash, Memory, Latency & Security Failure Profile
- **Mid-Execution Crash:** Original photos untouched; cache write (`image.save(converted)`) is not atomic — a crash mid-save could leave a half-written cache JPEG that returns `converted.exists() == True` on retry!
- **Resource / Latency Profile:** Base64 inflates size by ~33%. `path.read_bytes()` reads up to 25 MB into RAM once for SHA-256 and once for encoding. First AVIF resize takes ~50–200 ms; cached hits are `<1 ms`.
- **Security & Privacy Surface:** Strong defense against path traversal, null bytes, remote SSRF URLs, symlink escapes, and >25 MB DoS. **Subtle gap:** `image_utils.py:47` checks `if suffix and suffix not in ALLOWED_IMAGE_EXTENSIONS` — a filename with **no extension** (e.g., `images/foo`) bypasses the extension check!

---

## Section 8: Rule, Math, or Prompt Anatomy
- `RESIZE_THRESHOLD_BYTES = 2 MB`: Keeps base64 payload (~2.67 MB) under strict provider limits (avoiding HTTP `413`).
- `MAX_IMAGE_FILE_BYTES = 25 MB`: Prevents memory exhaustion / decompression bombs during hashing and Pillow decoding.
- `quality = 85 if needs_resize else 92`: Slightly higher compression when downscaling large photos; near-lossless when only transcoding AVIF→JPEG.

---

## Section 9: Dependency & Call-Graph Map
- **Bricks Imported From Earlier Levels:** Stdlib + lazy `pillow` / `pillow_avif` (`Level 1.1`).
- **Forward Pointer Only:** Imported by `multimodal_helpers.py` (`3.1`), `vision_failover.py` (`4.1`–`4.3`), `claim_review_pipeline.py` (`5.2`, `5.5`), and tested in `test_image_utils.py` & `test_security_and_image_utils.py` (`7.3`).

---

## Section 10: Engineering Trade-Offs, Brutally Honest Code Audit & MNC Interview Prep
- **Trade-Off:** Disk-cached resized JPEGs vs in-memory resizing every run — avoids re-decoding Pillow images across retries and failover providers, at the cost of a hidden `.orchestrate_image_cache/` folder.
- **Brutally Honest Code Audit:**
  1. `image_utils.py:147`: `image.save(converted, ...)` writes directly instead of atomically (`tmp` + `os.replace`) — crash mid-save leaves a corrupt cache hit.
  2. `image_utils.py:118`: `hashlib.sha256(path.read_bytes())` loads up to 25 MB into RAM instead of reusing `utils.sha256_file()` (64 KB streaming)!
  3. `image_utils.py:47`: Extensionless paths pass `validate_relative_image_path()`.
- **3 MNC Interview Questions & Senior-Level Answers:**
  1. *Security:* **Why isn't checking `".." in path` enough to prevent path traversal?** → Symlinks inside the allowed directory can point outside it; calling `.resolve()` on both base and candidate followed by `is_relative_to()` defeats symlink escapes.
  2. *Debugging:* **Why did a `.jpg` file still get rejected by OpenAI/Groq vision APIs?** → It contained AVIF bytes (`ftypavif` magic header) inside a `.jpg` filename; sniffing the first 16 bytes detects the true MIME type and converts it to real JPEG.
  3. *Performance:* **Why anchor `"Image ID: img_1"` immediately before each `image_url`?** → Multi-image LLMs confuse indices across 3–6 images without explicit interleaved labels, lowering `supporting_image_ids` accuracy.

---

## Section 11: Hands-On Break-It & Rebuild-From-Scratch Lab
- **Break-It Experiment:** Run `./venv/bin/python -m unittest tests/test_security_and_image_utils.py -v` to watch traversal, null byte, URL, symlink escape, empty file, and oversized cap tests execute.
- **Rebuild-From-Scratch Target:** Rewrite `resolve_safe_image_path()` and `_magic_mime_type()` (35 lines) from scratch without AI.
- **Suggested Bonus Test:** Verify that `normalize_image_for_api` on a `>2 MB` PNG creates a `*-resized.jpg` inside `.orchestrate_image_cache/` with dimensions `<= 1024×1024`.

---

## Section 12: Mastery Gate (Do Not Advance Until You Pass)
1. What magic bytes identify JPEG vs PNG vs AVIF?
   <details><summary>Reveal Answer</summary>JPEG: `\xff\xd8\xff`; PNG: `\x89PNG\r\n\x1a\n`; AVIF: `ftypavif` or `ftypavis` within the first 16 bytes.</details>
2. Why does `image_utils.py` have BOTH a 2 MB constant and a 25 MB constant?
   <details><summary>Reveal Answer</summary>2 MB triggers automatic LANCZOS downscaling to keep API payloads under `413` limits; 25 MB is a hard security cap rejecting oversized files before hashing or decoding.</details>
3. What happens in `validate_relative_image_path("images/no_ext")`?
   <details><summary>Reveal Answer</summary>It returns `"images/no_ext"` without raising, because line 47 only checks `ALLOWED_IMAGE_EXTENSIONS` when `suffix` is truthy.</details>
4. Pitch `image_utils.py` in 30 seconds.
   <details><summary>Reveal Answer</summary>`image_utils.py` is the security and preprocessing gate for claim photos: it blocks traversal/symlinks/URLs/oversized files, sniffs magic bytes to catch AVIF-in-JPEG, deterministically caches LANCZOS-resized sub-2MB JPEGs, and builds Image-ID-anchored base64 payloads.</details>

