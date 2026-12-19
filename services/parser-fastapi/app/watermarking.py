from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from .security import sanitize_label


@dataclass(frozen=True, slots=True)
class WatermarkSpec:
    banner_text: str
    recipient_label: str
    recipient_email: str
    timestamp_iso: str

    @classmethod
    def build(
        cls,
        *,
        banner_text: str,
        recipient_label: str,
        recipient_email: str,
        timestamp_iso: str | None = None,
    ) -> WatermarkSpec:
        stamp = timestamp_iso or datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        return cls(
            banner_text=sanitize_label(banner_text, max_len=64, fallback="CONTROLLED COPY"),
            recipient_label=sanitize_label(recipient_label, max_len=80, fallback="Authorized User"),
            recipient_email=sanitize_label(recipient_email, max_len=120, fallback=""),
            timestamp_iso=sanitize_label(stamp, max_len=40, fallback=""),
        )

    def footer_line(self) -> str:
        parts = [f"Downloaded by: {self.recipient_label}"]
        if self.recipient_email:
            parts.append(f"<{self.recipient_email}>")
        if self.timestamp_iso:
            parts.append(f"at {self.timestamp_iso}")
        return " ".join(parts)


def stamp_pdf_watermark(pdf_bytes: bytes, spec: WatermarkSpec) -> bytes:
    """Apply a diagonal banner watermark and audit footer to every PDF page via PyMuPDF."""
    try:
        import fitz  # type: ignore[import-untyped]
    except ImportError as exc:
        raise RuntimeError("PyMuPDF (fitz) is required for PDF watermarking.") from exc

    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    try:
        footer = spec.footer_line()
        for page in doc:
            rect = page.rect
            center = fitz.Point(rect.width * 0.16, rect.height * 0.62)
            page.insert_text(
                center,
                spec.banner_text,
                fontsize=34,
                color=(0.72, 0.76, 0.82),
                rotate=30,
                overlay=True,
                fill_opacity=0.28,
            )
            footer_rect = fitz.Rect(24, rect.height - 26, rect.width - 24, rect.height - 8)
            page.insert_textbox(
                footer_rect,
                footer,
                fontsize=8,
                color=(0.35, 0.39, 0.45),
                align=fitz.TEXT_ALIGN_CENTER,
                overlay=True,
            )
        return bytes(doc.tobytes(deflate=True, garbage=3))
    finally:
        doc.close()
