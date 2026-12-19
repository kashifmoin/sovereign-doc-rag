from __future__ import annotations

from dataclasses import asdict
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile, status
from fastapi.responses import Response

from .config import Settings
from .extractor import extract_pdf
from .security import sanitize_filename, validate_pdf_payload, verify_api_key
from .watermarking import WatermarkSpec, stamp_pdf_watermark


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.from_env(require_key=True)
    api = FastAPI(
        title="SovereignDoc Bilingual PDF Parser",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
    )

    def require_internal_key(
        x_internal_api_key: Annotated[str | None, Header(alias="X-Internal-Api-Key")] = None,
    ) -> None:
        if not verify_api_key(x_internal_api_key, cfg.internal_api_key):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or missing internal service API key.",
            )

    @api.get("/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "service": "sovereign-doc-parser",
            "ocr_languages": cfg.ocr_languages,
            "max_pdf_bytes": cfg.max_pdf_bytes,
        }

    @api.post("/parse", dependencies=[Depends(require_internal_key)])
    async def parse_pdf(file: UploadFile = File(...)) -> dict[str, object]:  # noqa: B008
        safe_name = sanitize_filename(file.filename)
        payload = await file.read(cfg.max_pdf_bytes + 1)
        try:
            validate_pdf_payload(payload, max_bytes=cfg.max_pdf_bytes)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

        result = extract_pdf(payload, cfg)
        return {
            "filename": safe_name,
            "engine": result.engine,
            "page_count": result.page_count,
            "ocr_quality_score": result.ocr_quality_score,
            "pages": [asdict(page) for page in result.pages],
            "chunks": [
                {
                    "chunk_index": chunk.chunk_index,
                    "page_number": chunk.page_number,
                    "section_hint": chunk.section_hint,
                    "article_numbers": list(chunk.article_numbers),
                    "content": chunk.content,
                }
                for chunk in result.chunks
            ],
        }

    @api.post("/watermark", dependencies=[Depends(require_internal_key)])
    async def watermark_pdf(
        file: UploadFile = File(...),  # noqa: B008
        recipient_label: str = Form("Authorized User"),
        recipient_email: str = Form(""),
    ) -> Response:
        safe_name = sanitize_filename(file.filename, fallback="controlled-copy.pdf")
        payload = await file.read(cfg.max_pdf_bytes + 1)
        try:
            validate_pdf_payload(payload, max_bytes=cfg.max_pdf_bytes)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc

        spec = WatermarkSpec.build(
            banner_text=cfg.watermark_label,
            recipient_label=recipient_label,
            recipient_email=recipient_email,
        )
        stamped = stamp_pdf_watermark(payload, spec)
        return Response(
            content=stamped,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_name}"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    return api


# Lazy module-level app initialization so pure unit tests can import submodules without env secrets.
if __name__ == "app.main":
    try:
        app = create_app()
    except RuntimeError:
        app = None  # type: ignore[assignment]
