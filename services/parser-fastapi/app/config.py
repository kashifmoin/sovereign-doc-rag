from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Settings:
    internal_api_key: str
    max_pdf_bytes: int = 50 * 1024 * 1024
    ocr_languages: str = "eng+ara"
    ocr_dpi: int = 200
    min_native_chars_per_page: int = 40
    watermark_label: str = "CONTROLLED COPY"
    chunk_size: int = 1100
    chunk_overlap: int = 200

    @classmethod
    def from_env(cls, *, require_key: bool = True) -> Settings:
        api_key = os.getenv("INTERNAL_API_KEY", "").strip()
        if require_key and len(api_key) < 24:
            raise RuntimeError(
                "INTERNAL_API_KEY must be set to a random secret of at least 24 characters."
            )

        max_bytes = int(os.getenv("MAX_PDF_BYTES", str(50 * 1024 * 1024)))
        if max_bytes <= 0 or max_bytes > 200 * 1024 * 1024:
            raise ValueError("MAX_PDF_BYTES must be between 1 byte and 200 MiB.")

        return cls(
            internal_api_key=api_key,
            max_pdf_bytes=max_bytes,
            ocr_languages=os.getenv("OCR_LANGUAGES", "eng+ara").strip() or "eng+ara",
            ocr_dpi=max(100, min(400, int(os.getenv("OCR_DPI", "200")))),
            min_native_chars_per_page=max(
                0, int(os.getenv("MIN_NATIVE_CHARS_PER_PAGE", "40"))
            ),
            watermark_label=os.getenv("WATERMARK_LABEL", "CONTROLLED COPY").strip()
            or "CONTROLLED COPY",
            chunk_size=max(200, int(os.getenv("RAG_CHUNK_SIZE", "1100"))),
            chunk_overlap=max(0, int(os.getenv("RAG_CHUNK_OVERLAP", "200"))),
        )
