<?php

declare(strict_types=1);

namespace App\Http\Controllers;

use App\Rag\HybridRetriever;
use App\Rag\SseEventEncoder;
use App\Security\ClearancePolicy;
use Illuminate\Http\Request;
use Symfony\Component\HttpFoundation\StreamedResponse;

/**
 * Reference Laravel 13 controller blueprint for live SSE streaming RAG responses.
 * Sources are emitted BEFORE token generation so the UI highlights matched pages in milliseconds
 * while the CPU-only Ollama model streams answer tokens incrementally.
 */
final class QueryStreamController
{
    public function __construct(
        private readonly HybridRetriever $retriever,
    ) {
    }

    public function stream(Request $request): StreamedResponse
    {
        $validated = $request->validate([
            'question' => ['required', 'string', 'min:3', 'max:2000'],
            'category' => ['nullable', 'string', 'max:100'],
            'top_k' => ['nullable', 'integer', 'min:1', 'max:16'],
        ]);

        $user = $request->user();
        $allowedClearances = ClearancePolicy::allowedLevelsFor((string) $user->max_clearance);
        $topK = (int) ($validated['top_k'] ?? 8);
        $sqlPlan = $this->retriever->buildPgVectorSql(
            allowedClearances: $allowedClearances,
            limit: $topK,
            category: $validated['category'] ?? null,
        );

        return response()->stream(function () use ($sqlPlan, $validated): void {
            // 1. Embed $validated['question'] via internal Ollama bge-m3 client and execute $sqlPlan.
            // 2. Emit matched source citations immediately before LLM generation starts:
            echo SseEventEncoder::encode('sources', [
                'citations' => [],
                'sql_preview_keys' => array_keys($sqlPlan['bindings']),
            ]);
            @ob_flush();
            flush();

            // 3. Stream Ollama NDJSON chunks as SSE 'token' events, then persist privately under user_id.
            echo SseEventEncoder::encode('done', [
                'status' => 'blueprint',
                'question_length' => mb_strlen((string) $validated['question']),
            ]);
            @ob_flush();
            flush();
        }, 200, SseEventEncoder::streamHeaders());
    }
}
