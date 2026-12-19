<?php

declare(strict_types=1);

namespace App\Jobs;

/**
 * Reference Laravel 13 queued job blueprint for asynchronous CPU PDF ingestion:
 * 1. Sends PDF stream + X-Internal-Api-Key header to http://parser:8091/parse.
 * 2. Stores per-page text + ocr_quality_score inside document_pages.
 * 3. Requests batch embeddings from internal Ollama (bge-m3:latest).
 * 4. Inserts chunks with denormalized clearance_level into document_chunks.
 * 5. Updates document index_status = 'ready' (or 'failed' with bounded retry backoff).
 */
final class IndexDocumentJob
{
    public int $tries = 3;

    public int $timeout = 300;

    /** @var list<int> */
    public array $backoff = [10, 30, 90];

    public function __construct(
        public readonly string $documentId,
        public readonly string $storageKey,
        public readonly string $clearanceLevel,
    ) {
    }

    /**
     * @return array<string, mixed>
     */
    public function payloadContract(): array
    {
        return [
            'document_id' => $this->documentId,
            'storage_key' => $this->storageKey,
            'clearance_level' => $this->clearanceLevel,
            'tries' => $this->tries,
            'timeout_seconds' => $this->timeout,
            'backoff_seconds' => $this->backoff,
        ];
    }
}
