from __future__ import annotations

import base64
import hashlib
import mimetypes
import os
from pathlib import Path, PurePosixPath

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


def validate_relative_image_path(raw_path: str) -> str:
    """Validate that an image path string is safe and relative (no traversal)."""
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
    """Resolve a validated relative image path strictly within base_dir."""
    safe_rel = validate_relative_image_path(raw_path)
    resolved_base = base_dir.resolve()
    candidate = (resolved_base / safe_rel).resolve()
    if not candidate.is_relative_to(resolved_base):
        raise ImageValidationError(
            f"Resolved image path escapes base directory: {raw_path}"
        )
    return candidate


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
    """Ensure an image file exists, is readable, and obeys the hard size cap."""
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


def normalize_image_for_api(path_like: str | Path) -> Path:
    """Return an API-supported image path, converting AVIF/mislabeled files to JPEG.

    Automatically downscales images larger than 2MB to 1024x1024 using LANCZOS
    to prevent 413 Payload Too Large errors, while enforcing a 25MB hard safety cap.
    """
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
        import pillow_avif  # noqa: F401  # registers AVIF support with Pillow
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "Unsupported image format detected and conversion dependencies are missing. "
            "Install pillow and pillow-avif-plugin."
        ) from exc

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
        content.append(
            {
                "type": "image_url",
                "image_url": image_url,
            }
        )
    return content
