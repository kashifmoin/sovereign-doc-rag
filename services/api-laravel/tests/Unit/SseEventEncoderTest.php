<?php

declare(strict_types=1);

namespace Tests\Unit;

use App\Rag\SseEventEncoder;
use InvalidArgumentException;
use PHPUnit\Framework\TestCase;

final class SseEventEncoderTest extends TestCase
{
    public function testEncodesValidUtf8EventFrame(): void
    {
        $frame = SseEventEncoder::encode('token', ['delta' => 'مرحبا / Hello']);
        self::assertSame("event: token\ndata: {\"delta\":\"مرحبا / Hello\"}\n\n", $frame);
    }

    public function testRejectsUnknownEventType(): void
    {
        $this->expectException(InvalidArgumentException::class);
        SseEventEncoder::encode('script_inject', ['x' => 1]);
    }

    public function testStreamHeadersDisableBuffering(): void
    {
        $headers = SseEventEncoder::streamHeaders();
        self::assertSame('text/event-stream; charset=UTF-8', $headers['Content-Type']);
        self::assertSame('no', $headers['X-Accel-Buffering']);
        self::assertStringContainsString('no-store', $headers['Cache-Control']);
    }
}
