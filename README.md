# SovereignDoc RAG

**Air-gapped, bilingual (English / Arabic RTL) document intelligence and RAG reference architecture.**

Designed for regulated enterprises, legal teams, and compliance departments that require **100% on-premise inference**, **4-tier RBAC document clearance pre-filtering**, **OCR-first bilingual ingestion**, **live Server-Sent Events (SSE) streaming**, and **dynamic download watermarking** — running reliably on **CPU-only servers with zero external cloud API calls**.

> **Reference Showcase:** This repository is a clean-room, open-source architectural blueprint and verified core implementation (MIT-licensed). All schemas, sample policies, and benchmarks use 100% synthetic data.

---

## Architecture Overview

Six isolated containers run across two Docker networks: only `nginx` binds to localhost on `edge_net`, while `postgres`, `parser`, `queue-worker`, and `ollama` sit exclusively on an `internal: true` network with **no outbound internet egress**.

```mermaid
flowchart LR
    U["Browser / Client<br/>(EN LTR & AR RTL)"] -->|HTTPS via TLS Proxy| N["nginx :8080<br/>(SSE no-buffer, CSP)"]

    subgraph edge_net ["Edge Network"]
        N -->|FastCGI :9000| A["api (Laravel 13 / PHP 8.3)<br/>RBAC + Hybrid RAG + SSE"]
    end

    subgraph internal_net ["Air-Gapped Internal Network (internal: true)"]
        A -->|"SQL + HNSW pre-filter"| P[("postgres 16 + pgvector<br/>vector(1024) + TSV")]
        A -->|"Enqueue OCR jobs"| P
        A -->|"POST /watermark<br/>X-Internal-Api-Key"| F["parser (FastAPI / Python 3.12)<br/>PyMuPDF + Tesseract EN+AR"]
        A -->|"NDJSON chat stream<br/>& bge-m3 embed"| O["ollama (CPU-only)<br/>qwen2.5 + bge-m3"]

        W["queue-worker<br/>(Laravel Queue)"] -->|"Poll jobs & store chunks"| P
        W -->|"POST /parse<br/>X-Internal-Api-Key"| F
        W -->|"Batch embeddings"| O
    end
```

---

## Core Engineering Highlights

| Capability | Design Choice | Why It Matters |
|---|---|---|
| **Air-Gap Isolation** | Dual Docker bridge networks (`internal: true` for data/AI plane) | Compromised parser/DB/LLM containers cannot exfiltrate documents externally. |
| **Zero-Leak RBAC** | 4-tier clearance (`general`, `internal`, `restricted`, `confidential`) denormalized onto `document_chunks` | Clearance is enforced **inside the `WHERE` clause before HNSW vector scoring** — unauthorized chunks never enter prompt context. |
| **Bilingual EN/AR Parity** | Matched Python + PHP normalizers (NFKC presentation forms, diacritics/tatweel, `أ/إ/آ → ا`, `ة → ه`, `ى → ي`, Eastern Arabic digits `٠-٩ → 0-9`) | Identical article/clause extraction (`Article 14` ↔ `المادة ١٤`) across ingestion and retrieval. |
| **Old vs. New Diffing** | Explicit `version_status` (`active`, `amendment`, `superseded`) + balanced top-K selection | Comparison queries surface both current and superseded policy versions instead of starving the older clause. |
| **Fast Perceived Latency** | Live SSE streaming (`sources` emitted first, then streamed `token` frames) + `X-Accel-Buffering: no` | Users see matched PDF pages within milliseconds while CPU LLM generation streams live. |
| **Service Auth & Safety** | Constant-time `hmac.compare_digest` internal API key, `%PDF-` magic-byte check, size cap, filename traversal guard, non-root containers, read-only root filesystems | Hardened microservice boundaries with fail-fast environment config (no hardcoded fallback secrets). |
| **Private Chat Governance** | `ClearancePolicy::canReadPrivateQuery()` enforces strict owner-only access; admins see aggregates & append-only audit logs | Protects staff confidentiality without sacrificing compliance visibility. |

---

## Quick Start (Docker Compose)

```bash
cp .env.example .env
# Populate REQUIRED secrets in .env (generate with `openssl rand -base64 32`):
#   APP_KEY, DB_PASSWORD, INTERNAL_API_KEY

docker compose config --quiet
docker compose up -d --build
```

For air-gapped model staging (`bge-m3:latest` + `qwen2.5:7b` / `qwen2.5:14b`) and offline USB tar export, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Verified Local Tests & Benchmarks

Both core services ship with automated unit tests and zero-secret validation:

```powershell
# Run Python unit tests, PHP lint + PHPUnit, Compose validation, and leak scan
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/verify_all.ps1
```

Or run each suite directly:

```bash
# Python parser service (stdlib unittest locally, pytest + ruff in CI)
cd services/parser-fastapi
python -m unittest discover -s tests -v

# PHP/Laravel domain core (PHPUnit 11)
cd services/api-laravel
composer install
vendor/bin/phpunit

# Secret & hygiene scan
python scripts/leak_scan.py --strict
```

### Measured Local Results

| Suite | Result |
|---|---|
| `services/api-laravel` (PHPUnit 11.5.58 / PHP 8.4.26) | **18 tests, 61 assertions — 100% PASS (0.015s)** |
| `services/parser-fastapi` (Python 3.12.12 core unittest) | **15/15 PASS (0.001s)** (`4` FastAPI HTTP contract tests run in CI with `fastapi` + `httpx`) |
| `docker compose config --quiet` (Docker 29.10.1) | **PASS** (ephemeral runtime env vars) |
| `scripts/leak_scan.py --strict` | **PASS** (0 secrets / 0 weak defaults / 0 committed `.env` files) |

### Measured CPU Micro-Benchmark (`scripts/benchmark_retrieval.py`)

Measured on `Windows 11 (AMD64)`, `Intel Core Ultra 5 245KF` (14 cores), `63.5 GB RAM`, `Python 3.12.12`, **200 synthetic bilingual EN/AR pages → 600 chunks**, `128`-dim loop baseline, `100` queries:

- **Ingestion preprocessing** (NFKC normalization, OCR score heuristic, overlapping chunking, article extraction): **202.42 ms total (1.01 ms/page)**
- **Hybrid ranking latency**: **p50 = 11.93 ms · p95 = 13.13 ms · p99 = 13.39 ms**
- **Average synthetic OCR quality score**: **98.87 / 100**

See [docs/BENCHMARKS.md](docs/BENCHMARKS.md) for methodology, the difference between the Python loop baseline and production `pgvector` HNSW, and the CPU-only RAM/model deployment sizing matrix.

---

## Repository Map

```text
sovereign-doc-rag/
├── .github/workflows/ci.yml             # Secret scan, Ruff/Pytest, PHP lint/PHPUnit, Compose & benchmark smoke
├── docker-compose.yml                   # 6-container air-gapped stack (internal: true + fail-fast secrets)
├── docker/
│   ├── nginx/default.conf               # SSE unbuffered proxy + security headers + dotfile deny
│   ├── php/Dockerfile                   # Non-root PHP 8.3-FPM + OPcache + pdo_pgsql + pcntl
│   └── parser/Dockerfile                # Non-root Python 3.12-slim + Tesseract EN/AR + poppler
├── database/schema.sql                  # PostgreSQL 16 + pgvector HNSW + RBAC + audit schema
├── services/
│   ├── parser-fastapi/                  # Bilingual normalizer, OCR extractor, watermarking, API-key guard + tests
│   └── api-laravel/                     # Laravel 13 route/controller/job blueprints + PHP 8.3 RAG core + PHPUnit
├── scripts/
│   ├── benchmark_retrieval.py           # Reproducible synthetic EN/AR CPU benchmark harness
│   ├── leak_scan.py                     # Automated secret & hygiene gate (supports external denylist)
│   └── verify_all.ps1                   # One-command local verifier
├── samples/synthetic_policies.json      # Synthetic superseded/active bilingual policy fixtures
└── docs/
    ├── ARCHITECTURE.md                  # Isolation, ingestion pipeline, air-gap transfer, pgvector HNSW design
    ├── BENCHMARKS.md                    # Measured micro-benchmarks & CPU-only model sizing guide
    ├── RBAC-AND-SSE-BLUEPRINT.md        # Clearance matrix, private chat isolation, throttle, SSE wire contract
    └── SECURITY-CHECKLIST.md            # Hardening & OWASP LLM Top 10 controls
```

---

## License

[MIT](LICENSE) — Copyright (c) 2026 Syed Uddin.
