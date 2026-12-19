# CPU-Only Benchmarks & Hardware Sizing

This document strictly separates **measured local micro-benchmarks** (directly reproducible via `scripts/benchmark_retrieval.py`) from **reference deployment sizing envelopes** for full end-to-end CPU Ollama inference.

---

## 1. Measured Local Micro-Benchmark (Reproducible)

Command executed:

```bash
python scripts/benchmark_retrieval.py --docs 200 --dims 128 --queries 100
```

Environment:
- **Host CPU:** Intel Core Ultra 5 245KF (14 cores / 14 threads)
- **Host RAM:** 63.5 GB
- **OS / Runtime:** Windows 11 (AMD64), Python 3.12.12
- **Corpus:** 200 synthetic bilingual EN/AR pages → **600 overlapping chunks** (`chunk_size=1100`, `overlap=200`)

Measured results:

| Metric | Measured Value | Notes |
|---|---:|---|
| Ingestion preprocessing (total) | **202.42 ms** | NFKC cleanup + OCR heuristic + chunking + article extraction |
| Ingestion preprocessing (per page) | **1.01 ms/page** | Excludes PDF rasterization / Tesseract OCR |
| Average OCR quality heuristic | **98.87 / 100** | Clean synthetic Unicode EN/AR fixtures |
| Hybrid ranker p50 latency | **11.93 ms** | Pure Python loop cosine (`128`-d) + lexical + article boost |
| Hybrid ranker p95 latency | **13.13 ms** | 100 queries across 600 chunks |
| Hybrid ranker p99 latency | **13.39 ms** | Single-threaded Python process |

> **Why production uses `pgvector` HNSW instead of an application loop:** Pure Python/PHP cosine scans scale `O(N × D)` in request memory. Offloading vector distance to PostgreSQL 16 + `pgvector` HNSW keeps per-query memory flat and avoids loading chunk vectors out of the database on every request.

---

## 2. Reference CPU-Only Deployment Sizing Matrix

These are **planning envelopes** (not benchmark claims from this CI run) to guide model selection based on server RAM when no GPU is present:

| Deployment Tier | Concurrent Staff | CPU | System RAM | Disk (SSD/NVMe) | Recommended Models | Expected UX Tradeoff |
|---|---:|---|---:|---:|---|---|
| **Workstation (CPU)** | 1–5 | 8+ cores | 16 GB | 40 GB free | `qwen2.5:3b` + `bge-m3:latest` | Lowest RAM footprint; fast first token; lighter reasoning depth |
| **Department Server (CPU)** | 5–25 | 16+ cores | 32–64 GB | 100 GB free | `qwen2.5:7b` + `bge-m3:latest` | Balanced EN/AR fluency and grounded citation accuracy |
| **High-Accuracy CPU / Hybrid** | 15–50 | 16–32+ cores | 64+ GB | 200 GB NVMe | `qwen2.5:14b` + `bge-m3:latest` | Strongest multi-clause diff reasoning; higher per-token CPU latency |
| **Optional GPU Node** | 25–100+ | 16+ cores + 16–24 GB VRAM | 64 GB | 250 GB NVMe | `qwen2.5:14b` + `bge-m3:latest` | Recommended when sub-second full answers are required under concurrency |

---

## 3. CPU Optimization Levers

1. **Stream sources first via SSE:** Emit matched citations immediately after retrieval so users can inspect highlighted source pages while the CPU LLM warms up and generates tokens.
2. **Keep models resident (`OLLAMA_KEEP_ALIVE=10m`):** Eliminates cold disk-to-RAM model reloads between consecutive staff queries.
3. **Bound prompt context (`OLLAMA_NUM_CTX=8192`, `RAG_TOP_K=6–8`):** On CPU-only servers, prefill time scales heavily with prompt length. Tighter chunk caps improve TTFT dramatically.
4. **Cap concurrency (`OLLAMA_NUM_PARALLEL=2`):** Prevents CPU thrashing and L3 cache eviction when multiple users ask questions simultaneously.
5. **Native-first OCR routing:** Only invoke Tesseract (`eng+ara`) when PyMuPDF native text extraction yields fewer than `MIN_NATIVE_CHARS_PER_PAGE` (default `40`) characters, keeping born-digital PDF ingestion near-instant.
6. **Cache compiled PHP (`OPcache validate_timestamps=0`):** Eliminates filesystem stat overhead on API workers.
