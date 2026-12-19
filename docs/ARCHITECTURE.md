# Architecture Deep Dive

## 1. Six-Container Air-Gapped Topology

The stack runs as six single-responsibility containers split across two Docker bridge networks:

| Service | Network(s) | Exposure | Hardening Highlights |
|---|---|---|---|
| `nginx` | `edge_net` | `127.0.0.1:${APP_PORT}:8080` | `server_tokens off`, `read_only: true`, CSP & frame headers, `X-Accel-Buffering: no` for SSE |
| `api` | `edge_net`, `internal_net` | Internal `:9000` | Non-root `appuser`, OPcache, `expose_php=Off`, `no-new-privileges` |
| `queue-worker` | `internal_net` only | None | Bounded retries (`--tries=3 --backoff=10 --timeout=300`), non-root |
| `parser` | `internal_net` only | Internal `:8091` | Non-root `parser`, `read_only: true` + `noexec` tmpfs, `X-Internal-Api-Key` auth |
| `ollama` | `internal_net` only | Internal `:11434` | Local CPU-only model inference & `bge-m3` embeddings; zero outbound egress |
| `postgres` | `internal_net` only | Internal `:5432` | PostgreSQL 16 + `pgvector`, fail-fast `POSTGRES_PASSWORD`, healthcheck-gated |

Because `internal_net` sets `internal: true`, neither the database, PDF parser, queue worker, nor local LLM container can initiate outbound internet connections.

---

## 2. Asynchronous Ingestion Pipeline

```mermaid
sequenceDiagram
    participant Admin as Admin User
    participant API as Laravel API
    participant DB as PostgreSQL (pgvector)
    participant Q as queue-worker
    participant P as FastAPI Parser
    participant O as Ollama (bge-m3)

    Admin->>API: POST /api/documents (PDF + clearance tier)
    API->>DB: Insert document (index_status='queued', sha256)
    API-->>Admin: 202 Accepted (non-blocking)
    Q->>DB: Claim IndexDocumentJob
    Q->>P: POST /parse (X-Internal-Api-Key, PDF bytes)
    P->>P: Validate %PDF- & size -> PyMuPDF -> Tesseract EN+AR fallback
    P-->>Q: Pages, OCR %, section hints, article_numbers, chunks
    Q->>O: Batch embed chunks (bge-m3, 1024-d)
    O-->>Q: Embedding vectors
    Q->>DB: Upsert document_pages + document_chunks (denormalized clearance_level)
    Q->>DB: Mark index_status='ready'
```

Decoupling OCR and embedding generation behind `queue-worker` prevents HTTP gateway timeouts during batch multi-file uploads and isolates parser CPU spikes from live user Q&A.

---

## 3. Why Pre-Filtered `pgvector` HNSW Beats Post-Filtering

Naive RAG systems run a global nearest-neighbor search and drop unauthorized rows afterward ("post-filtering"). That creates two failure modes:

1. **Recall collapse:** If the top `k` global hits belong to a `confidential` document, an `internal` user receives zero results even though valid `internal` chunks exist.
2. **Leakage risk:** Unauthorized chunks are fetched into application memory before filtering.

In `database/schema.sql`, `clearance_level` is denormalized onto `document_chunks` with a composite B-tree index (`idx_chunks_clearance_doc`) alongside the HNSW index (`m = 16`, `ef_construction = 64`) and GIN `tsvector` index (`idx_chunks_search_tsv`). `HybridRetriever::buildPgVectorSql()` filters **both** `c.clearance_level IN (...)` and `d.clearance_level IN (...)` inside SQL using bound parameters only.

### Production Scaling Note
For corpora under ~10k chunks, exact filtering plus HNSW works out of the box. At 100k+ chunks with skewed clearance tiers, enable `pgvector` 0.8+ iterative scans (`SET LOCAL hnsw.iterative_scan = 'relaxed_order';`) so the HNSW graph keeps traversing until `LIMIT k` authorized rows are collected.

---

## 4. Bilingual EN/AR Text Normalization Parity

Arabic PDFs frequently embed Unicode Presentation Forms (`U+FB50–FDFF`, `U+FE70–FEFF`), diacritics (tashkeel), tatweel stretching (`ـ`), inconsistent Alef/Teh Marbuta/Yeh glyphs, and Eastern Arabic-Indic numerals (`٠-٩`). Both services implement identical folding rules:

- Python: `services/parser-fastapi/app/text_normalizer.py`
- PHP: `services/api-laravel/app/Support/ArabicNormalizer.php`

This ensures a query written as `الماده ١٤ الاجازه` matches a chunk extracted as `المادة 14 — الإجازة السنوية`.

---

## 5. Air-Gapped / Offline Deployment Transfer

When the target host has zero internet access:

1. On an internet-connected staging machine, build images and pull `bge-m3:latest` plus the selected chat model into the `ollama_models` volume.
2. Export image layers and model weights to checksummed archives:
   ```bash
   docker save pgvector/pgvector:pg16 ollama/ollama:0.6.2 nginx:1.27-alpine \
     sovereign-doc-rag-api sovereign-doc-rag-parser \
     | gzip > sovereign-images.tar.gz
   sha256sum sovereign-images.tar.gz > sovereign-images.tar.gz.sha256

   docker run --rm -v sovereign-doc-rag_ollama_models:/src:ro -v "$PWD":/out \
     alpine:3.20 tar czf /out/ollama-models.tar.gz -C /src .
   sha256sum ollama-models.tar.gz > ollama-models.tar.gz.sha256
   ```
3. Verify SHA-256 checksums on the air-gapped server, load images with `docker load`, restore the model volume, and start with `docker compose up -d --no-build`.
