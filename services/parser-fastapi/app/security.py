from __future__ import annotations

import hmac
import os
import re

_PDF_MAGIC = b"%PDF-"
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
_HEADER_CTRL_RE = re.compile(r"[\r\n\x00-\x1f\x7f]+")


def verify_api_key(provided: str | None, expected: str) -> bool:
    """Constant-time verification of the internal service API key."""
    if not expected or not provided:
        return False
    return hmac.compare_digest(provided.strip().encode("utf-8"), expected.strip().encode("utf-8"))


def validate_pdf_payload(data: bytes, *, max_bytes: int) -> None:
    """Reject empty, oversized, or non-PDF payloads before touching any parser backend."""
    if not data:
        raise ValueError("Uploaded PDF payload is empty.")
    if len(data) > max_bytes:
        raise ValueError(f"Uploaded PDF exceeds maximum allowed size of {max_bytes} bytes.")
    if not data.startswith(_PDF_MAGIC):
        raise ValueError("Uploaded file is not a valid PDF (missing %PDF- header).")


def sanitize_filename(filename: str | None, *, fallback: str = "document.pdf") -> str:
    """Strip directory components and unsafe characters to prevent path traversal."""
    if not filename:
        return fallback
    base = os.path.basename(filename.replace("\\", "/")).strip()
    if base.lower().endswith(".pdf"):
        stem = base[:-4]
    else:
        stem = base
    cleaned_stem = _SAFE_NAME_RE.sub("_", stem).strip("._")
    if not cleaned_stem:
        return fallback
    ext = base[-4:] if base.lower().endswith(".pdf") else ".pdf"
    return f"{cleaned_stem}{ext}"[:120]


def sanitize_label(value: str | None, *, max_len: int = 120, fallback: str = "") -> str:
    """Remove control characters and newlines from watermark/header labels."""
    if not value:
        return fallback
    cleaned = _HEADER_CTRL_RE.sub(" ", value).strip()
    return (cleaned[:max_len]) if cleaned else fallback
