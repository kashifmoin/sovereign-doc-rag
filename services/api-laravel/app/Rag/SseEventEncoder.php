<?php

declare(strict_types=1);

namespace App\Rag;

use InvalidArgumentException;

/**
 * Formats Server-Sent Events (SSE) frames with strict event-type allowlist and buffering guards.
 */
final class SseEventEncoder
{
    /** @var list<string> */
    private const ALLOWED_EVENTS = ['sources', 'token', 'citation', 'done', 'error'];

    /**
     * @param  array<string, mixed>  $payload
     */
    public static function encode(string $event, array $payload): string
    {
        if (! in_array($event, self::ALLOWED_EVENTS, true)) {
            throw new InvalidArgumentException("Unsupported SSE event type: {$event}");
        }

        $json = json_encode($payload, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);

        return "event: {$event}\ndata: {$json}\n\n";
    }

    /**
     * @return array<string, string>
     */
    public static function streamHeaders(): array
    {
        return [
            'Content-Type' => 'text/event-stream; charset=UTF-8',
            'Cache-Control' => 'no-cache, no-store, must-revalidate',
            'X-Accel-Buffering' => 'no',
            'Connection' => 'keep-alive',
        ];
    }
}
