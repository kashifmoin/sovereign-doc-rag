<?php

declare(strict_types=1);

return [
    'ollama' => [
        'base_url' => rtrim((string) env('OLLAMA_BASE_URL', 'http://ollama:11434'), '/'),
        'chat_model' => (string) env('OLLAMA_CHAT_MODEL', 'qwen2.5:7b'),
        'deep_model' => (string) env('OLLAMA_DEEP_MODEL', 'qwen2.5:14b'),
        'embed_model' => (string) env('OLLAMA_EMBED_MODEL', 'bge-m3:latest'),
        'keep_alive' => (string) env('OLLAMA_KEEP_ALIVE', '10m'),
        'num_ctx' => (int) env('OLLAMA_NUM_CTX', 8192),
        'timeout' => (int) env('OLLAMA_TIMEOUT', 240),
    ],
    'parser' => [
        'base_url' => rtrim((string) env('PDF_PARSER_URL', 'http://parser:8091'), '/'),
        'internal_api_key' => (string) env('INTERNAL_API_KEY', ''),
        'timeout' => (int) env('PDF_PARSER_TIMEOUT', 180),
        'max_pdf_bytes' => (int) env('MAX_PDF_BYTES', 52428800),
    ],
    'retrieval' => [
        'chunk_size' => (int) env('RAG_CHUNK_SIZE', 1100),
        'chunk_overlap' => (int) env('RAG_CHUNK_OVERLAP', 200),
        'top_k' => (int) env('RAG_TOP_K', 8),
        'semantic_weight' => (float) env('RAG_SEMANTIC_WEIGHT', 0.72),
        'lexical_weight' => (float) env('RAG_LEXICAL_WEIGHT', 0.28),
    ],
    'auth' => [
        'max_attempts' => (int) env('AUTH_MAX_ATTEMPTS', 5),
        'lockout_seconds' => (int) env('AUTH_LOCKOUT_SECONDS', 60),
    ],
];
