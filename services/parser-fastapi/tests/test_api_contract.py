from __future__ import annotations

import unittest

try:
    from fastapi.testclient import TestClient  # type: ignore[import-untyped]

    from app.config import Settings
    from app.main import create_app

    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed in local stdlib environment")
class ApiContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api_key = "ci-test-key-0123456789abcdef012345"
        settings = Settings(internal_api_key=self.api_key, max_pdf_bytes=1024)
        self.client = TestClient(create_app(settings))

    def test_health_is_public_and_minimal(self) -> None:
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "ok")
        self.assertNotIn(self.api_key, str(body))

    def test_parse_requires_internal_api_key(self) -> None:
        resp = self.client.post(
            "/parse",
            files={"file": ("sample.pdf", b"%PDF-1.7\n", "application/pdf")},
        )
        self.assertEqual(resp.status_code, 401)

    def test_parse_rejects_non_pdf_magic_bytes(self) -> None:
        resp = self.client.post(
            "/parse",
            headers={"X-Internal-Api-Key": self.api_key},
            files={"file": ("fake.pdf", b"NOT_A_PDF", "application/pdf")},
        )
        self.assertEqual(resp.status_code, 422)

    def test_watermark_requires_internal_api_key(self) -> None:
        resp = self.client.post(
            "/watermark",
            files={"file": ("sample.pdf", b"%PDF-1.7\n", "application/pdf")},
        )
        self.assertEqual(resp.status_code, 401)


if __name__ == "__main__":
    unittest.main()
