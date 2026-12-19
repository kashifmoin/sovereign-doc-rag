#!/usr/bin/env python3
"""Reproducible CPU-only micro-benchmark for SovereignDoc RAG preprocessing & retrieval.

Uses 100% synthetic bilingual EN/AR documents so anyone can reproduce exact p50/p95/p99
timings on their own workstation without GPUs, Docker, or confidential files.
"""

from __future__ import annotations

import argparse
import math
import platform
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARSER_DIR = ROOT / "services" / "parser-fastapi"
sys.path.insert(0, str(PARSER_DIR))

from app.text_normalizer import (  # noqa: E402
    chunk_page_text,
    estimate_ocr_quality,
    extract_article_numbers,
    extract_search_terms,
    fold_for_search,
)


def make_synthetic_page(doc_idx: int, seed: int) -> str:
    topics = [
        ("Hybrid Work Schedule", "جدول العمل الهجين", "remote collaboration days"),
        ("Annual Leave Carryover", "ترحيل الإجازة السنوية", "unused paid leave"),
        ("Information Security Controls", "ضوابط أمن المعلومات", "encrypted storage access"),
        ("Vendor Procurement Thresholds", "حدود المشتريات للموردين", "three competitive quotes"),
        ("Travel Expense Reimbursement", "تعويض نفقات السفر", "itemized receipts submission"),
    ]
    title_en, title_ar, phrase = topics[(doc_idx + seed) % len(topics)]
    art = (doc_idx % 25) + 1
    en_block = (
        f"Article {art} - {title_en}\n"
        + (f"Section {art} requires clear audit records for {phrase} across departments. " * 14)
    )
    ar_block = (
        f"\n\nالمادة {art} - {title_ar}\n"
        + ("تُلزم هذه السياسة الموظفين بالالتزام بضوابط المراجعة الداخلية وتوثيق الطلبات المعتمدة. " * 10)
    )
    return en_block + ar_block


def cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return 0.0 if na == 0.0 or nb == 0.0 else dot / (na * nb)


def percentile(values: list[float], pct: float) -> float:
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return ordered[idx]


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark CPU bilingual chunking & hybrid ranking.")
    parser.add_argument("--docs", type=int, default=100, help="Number of synthetic bilingual pages.")
    parser.add_argument("--chunks-per-doc", type=int, default=0, help="Optional cap per doc (0=all).")
    parser.add_argument("--dims", type=int, default=128, help="Synthetic embedding vector dims for loop benchmark.")
    parser.add_argument("--queries", type=int, default=60, help="Number of retrieval queries to time.")
    args = parser.parse_args()

    rng = random.Random(42)

    # 1. Ingestion preprocessing benchmark (normalization + OCR score + chunking + article extraction)
    pages = [make_synthetic_page(i, i) for i in range(args.docs)]
    t0 = time.perf_counter()
    corpus_chunks: list[tuple[str, tuple[str, ...], list[float], str]] = []
    quality_scores: list[float] = []
    for doc_idx, page in enumerate(pages, start=1):
        quality_scores.append(estimate_ocr_quality(page))
        chunks = chunk_page_text(page, page_number=doc_idx, chunk_size=1100, overlap=200)
        if args.chunks_per_doc > 0:
            chunks = chunks[: args.chunks_per_doc]
        for ch in chunks:
            vec = [rng.uniform(-1.0, 1.0) for _ in range(args.dims)]
            corpus_chunks.append((fold_for_search(ch.content), ch.article_numbers, vec, "internal"))
    ingest_ms = (time.perf_counter() - t0) * 1000.0

    # 2. Hybrid retrieval micro-benchmark (in-memory CPU cosine + lexical + article boost)
    sample_queries = [
        "Article 7 hybrid work remote days",
        "المادة ١٤ ترحيل الاجازه السنويه",
        "vendor procurement competitive quotes",
        "information security encrypted storage",
        "المادة 3 ضوابط امن المعلومات",
    ]
    latencies_ms: list[float] = []
    for i in range(args.queries):
        q = sample_queries[i % len(sample_queries)]
        q_vec = [rng.uniform(-1.0, 1.0) for _ in range(args.dims)]
        q_terms = extract_search_terms(q)
        q_arts = set(extract_article_numbers(q))

        qt0 = time.perf_counter()
        scored = []
        for folded, arts, vec, clr in corpus_chunks:
            if clr not in ("general", "internal"):
                continue
            sem = max(0.0, cosine(q_vec, vec))
            hits = sum(1 for tok in q_terms if tok in folded)
            lex = (0.75 * (hits / max(1, len(q_terms)))) + (0.35 if q_arts.intersection(arts) else 0.0)
            scored.append((0.72 * sem) + (0.28 * min(1.0, lex)))
        scored.sort(reverse=True)
        _top_k = scored[:8]
        latencies_ms.append((time.perf_counter() - qt0) * 1000.0)

    print("SovereignDoc RAG — CPU Micro-Benchmark Report")
    print("=" * 56)
    print(f"Platform       : {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"Python         : {platform.python_version()}")
    print(f"Synthetic Docs : {args.docs} bilingual EN/AR pages -> {len(corpus_chunks)} chunks")
    print(f"Vector Dims    : {args.dims} (loop baseline; production uses pgvector HNSW 1024-d)")
    print(f"Avg OCR Score  : {statistics.mean(quality_scores):.2f} / 100")
    print(f"Ingest Total   : {ingest_ms:.2f} ms ({ingest_ms / max(1, args.docs):.2f} ms/page)")
    print(f"Query Count    : {args.queries}")
    print(f"Query Latency  : p50={percentile(latencies_ms, 50):.2f} ms | "
          f"p95={percentile(latencies_ms, 95):.2f} ms | "
          f"p99={percentile(latencies_ms, 99):.2f} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
