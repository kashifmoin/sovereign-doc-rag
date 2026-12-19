from __future__ import annotations

import unittest

from app.config import Settings
from app.security import (
    sanitize_filename,
    sanitize_label,
    validate_pdf_payload,
    verify_api_key,
)
from app.watermarking import WatermarkSpec


class SecurityTests(unittest.TestCase):
    def test_verify_api_key_constant_time(self) -> None:
        expected_val = "test-internal-value-0123456789abcdef"
        self.assertTrue(verify_api_key(expected_val, expected_val))
        self.assertTrue(verify_api_key(f"  {expected_val}  ", expected_val))
        self.assertFalse(verify_api_key("wrong-value", expected_val))
        self.assertFalse(verify_api_key(None, expected_val))
        self.assertFalse(verify_api_key("", expected_val))
        self.assertFalse(verify_api_key(expected_val, ""))

    def test_validate_pdf_payload_rejects_invalid_inputs(self) -> None:
        with self.assertRaisesRegex(ValueError, "empty"):
            validate_pdf_payload(b"", max_bytes=1024)

        with self.assertRaisesRegex(ValueError, "maximum"):
            validate_pdf_payload(b"%PDF-1.7" + b"0" * 100, max_bytes=50)

        with self.assertRaisesRegex(ValueError, "valid PDF"):
            validate_pdf_payload(b"<html>not a pdf</html>", max_bytes=1024)

        # Valid minimal magic header passes
        validate_pdf_payload(b"%PDF-1.7\n%EOF\n", max_bytes=1024)

    def test_sanitize_filename_blocks_path_traversal(self) -> None:
        self.assertEqual(sanitize_filename("../../etc/passwd"), "passwd.pdf")
        self.assertEqual(sanitize_filename("C:\\secret\\dir\\report v2.PDF"), "report_v2.PDF")
        self.assertEqual(sanitize_filename("../../../.pdf"), "document.pdf")
        self.assertEqual(sanitize_filename(None), "document.pdf")

    def test_sanitize_label_strips_control_chars(self) -> None:
        self.assertEqual(
            sanitize_label("Alice\r\nX-Injected: true\x00"),
            "Alice X-Injected: true",
        )

    def test_watermark_spec_builds_clean_footer(self) -> None:
        spec = WatermarkSpec.build(
            banner_text="CONTROLLED\nCOPY",
            recipient_label="Jane Doe\r\n",
            recipient_email="jane@example.org",
            timestamp_iso="2026-12-18 12:00 UTC",
        )
        self.assertEqual(spec.banner_text, "CONTROLLED COPY")
        self.assertEqual(
            spec.footer_line(),
            "Downloaded by: Jane Doe <jane@example.org> at 2026-12-18 12:00 UTC",
        )

    def test_settings_fails_closed_without_strong_key(self) -> None:
        import os

        old = os.environ.pop("INTERNAL_API_KEY", None)
        try:
            with self.assertRaises(RuntimeError):
                Settings.from_env(require_key=True)
        finally:
            if old is not None:
                os.environ["INTERNAL_API_KEY"] = old


if __name__ == "__main__":
    unittest.main()
