from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from claim_orchestrator.image_utils import (
    ImageValidationError,
    guess_mime_type,
    resolve_safe_image_path,
    validate_image_file,
    validate_relative_image_path,
)


class ImageSecurityTests(unittest.TestCase):
    def test_rejects_path_traversal(self) -> None:
        for bad in (
            "../secret.jpg",
            "images/../../etc/passwd",
            "..\\windows\\system32\\config.jpg",
        ):
            with self.assertRaises(ImageValidationError, msg=bad):
                validate_relative_image_path(bad)

    def test_rejects_absolute_url_null_and_bad_extension(self) -> None:
        for bad in (
            "/etc/passwd",
            "https://example.com/img.jpg",
            "images/a.jpg\x00.png",
            "images/script.py",
            "   ",
        ):
            with self.assertRaises(ImageValidationError, msg=bad):
                validate_relative_image_path(bad)

    def test_resolve_safe_image_path_blocks_symlink_escape(self) -> None:
        with TemporaryDirectory() as base, TemporaryDirectory() as outside:
            base_dir = Path(base)
            secret = Path(outside) / "escape.jpg"
            secret.write_bytes(b"\xff\xd8\xff\xe0data")
            link = base_dir / "link.jpg"
            link.symlink_to(secret)
            with self.assertRaises(ImageValidationError):
                resolve_safe_image_path("link.jpg", base_dir)

    def test_validate_image_file_rejects_empty_and_oversized(self) -> None:
        with TemporaryDirectory() as tmpdir:
            empty = Path(tmpdir) / "empty.jpg"
            empty.write_bytes(b"")
            with self.assertRaises(ImageValidationError):
                validate_image_file(empty)

            valid = Path(tmpdir) / "valid.png"
            valid.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 64)
            validate_image_file(valid)
            self.assertEqual(guess_mime_type(valid), "image/png")

            with patch("claim_orchestrator.image_utils.MAX_IMAGE_FILE_BYTES", 10):
                with self.assertRaises(ImageValidationError):
                    validate_image_file(valid)


if __name__ == "__main__":
    unittest.main()

