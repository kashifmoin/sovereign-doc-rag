from __future__ import annotations

import io
from dataclasses import dataclass

from .config import Settings
from .text_normalizer import (
    TextChunk,
    chunk_page_text,
    clean_extracted_text,
    estimate_ocr_quality,
)


@dataclass(frozen=True, slots=True)
class ParsedPage:
    page_number: int
    text: str
    ocr_used: bool
    ocr_confidence: float


@dataclass(frozen=True, slots=True)
class ParseResult:
    engine: str
    page_count: int
    ocr_quality_score: float
    pages: list[ParsedPage]
    chunks: list[TextChunk]


def extract_pdf(pdf_bytes: bytes, settings: Settings) -> ParseResult:
    """Extract EN/AR text with native-first PyMuPDF + Tesseract OCR fallback per page."""
    try:
        import fitz  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError("PyMuPDF (fitz) is required to parse PDF documents.") from exc

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    pages: list[ParsedPage] = []
    chunks: list[TextChunk] = []
    used_ocr = False
    chunk_cursor = 0

    try:
        for index, page in enumerate(doc, start=1):
            native_text = clean_extracted_text(page.get_text("text"))
            ocr_used = False

            if len(native_text) < settings.min_native_chars_per_page:
                ocr_text = _ocr_page_with_tesseract(
                    page, dpi=settings.ocr_dpi, langs=settings.ocr_languages
                )
                if len(ocr_text) > len(native_text):
                    native_text = ocr_text
                    ocr_used = True
                    used_ocr = True

            confidence = estimate_ocr_quality(native_text)
            pages.append(
                ParsedPage(
                    page_number=index,
                    text=native_text,
                    ocr_used=ocr_used,
                    ocr_confidence=confidence,
                )
            )
            page_chunks = chunk_page_text(
                native_text,
                page_number=index,
                chunk_size=settings.chunk_size,
                overlap=settings.chunk_overlap,
                start_index=chunk_cursor,
            )
            chunks.extend(page_chunks)
            chunk_cursor += len(page_chunks)

        avg_quality = (
            round(sum(p.ocr_confidence for p in pages) / len(pages), 2) if pages else 0.0
        )
        engine = "pymupdf+tesseract-eng+ara" if used_ocr else "pymupdf-native"
        return ParseResult(
            engine=engine,
            page_count=len(pages),
            ocr_quality_score=avg_quality,
            pages=pages,
            chunks=chunks,
        )
    finally:
        doc.close()


def _ocr_page_with_tesseract(page: object, *, dpi: int, langs: str) -> str:
    try:
        import pytesseract  # type: ignore[import-untyped]
        from PIL import Image
    except ImportError:
        return ""

    pixmap = page.get_pixmap(dpi=dpi)  # type: ignore[attr-defined]
    img_bytes = pixmap.tobytes("png")
    with Image.open(io.BytesIO(img_bytes)) as img:
        raw_text = pytesseract.image_to_string(img, lang=langs)
    return clean_extracted_text(str(raw_text))
