<?php

declare(strict_types=1);

namespace Tests\Unit;

use App\Security\LoginThrottler;
use PHPUnit\Framework\TestCase;

final class LoginThrottlerTest extends TestCase
{
    public function testBlocksAfterMaxFailuresWithinWindowAndResetsAfterExpiry(): void
    {
        $throttler = new LoginThrottler(maxAttempts: 5, windowSeconds: 60);
        $email = 'analyst@example.org';
        $ip = '192.0.2.10';

        for ($i = 0; $i < 4; $i++) {
            self::assertFalse($throttler->isBlocked($email, $ip, 1000 + $i));
            $remaining = $throttler->recordFailure($email, $ip, 1000 + $i);
            self::assertSame(4 - $i, $remaining);
        }

        self::assertSame(0, $throttler->recordFailure($email, $ip, 1004));
        self::assertTrue($throttler->isBlocked($email, $ip, 1010));
        self::assertGreaterThan(0, $throttler->retryAfterSeconds($email, $ip, 1010));

        // Different IP or email is unaffected
        self::assertFalse($throttler->isBlocked($email, '192.0.2.20', 1010));
        self::assertFalse($throttler->isBlocked('other@example.org', $ip, 1010));

        // Once the oldest hit expires (> 60s), access is permitted again
        self::assertFalse($throttler->isBlocked($email, $ip, 1061));
    }

    public function testClearRemovesLockoutOnSuccessfulLogin(): void
    {
        $throttler = new LoginThrottler(maxAttempts: 2, windowSeconds: 60);
        $throttler->recordFailure('USER@EXAMPLE.ORG', '192.0.2.15', 500);
        $throttler->recordFailure('user@example.org', '192.0.2.15', 501);
        self::assertTrue($throttler->isBlocked('user@example.org', '192.0.2.15', 502));

        $throttler->clear('user@example.org', '192.0.2.15');
        self::assertFalse($throttler->isBlocked('user@example.org', '192.0.2.15', 502));
    }
}
