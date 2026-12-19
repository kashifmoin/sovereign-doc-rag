<?php

declare(strict_types=1);

namespace App\Security;

use InvalidArgumentException;

/**
 * Deterministic sliding-window brute-force throttle keyed by normalized email + IP.
 * Backed by Redis/database cache in production; pure in-memory store here for fast unit testing.
 */
final class LoginThrottler
{
    /** @var array<string, list<int>> */
    private array $attempts = [];

    public function __construct(
        private readonly int $maxAttempts = 5,
        private readonly int $windowSeconds = 60,
    ) {
        if ($this->maxAttempts < 1 || $this->windowSeconds < 1) {
            throw new InvalidArgumentException('Throttle thresholds must be positive integers.');
        }
    }

    public static function makeKey(string $email, string $ip): string
    {
        return hash('sha256', mb_strtolower(trim($email), 'UTF-8') . '|' . trim($ip));
    }

    public function isBlocked(string $email, string $ip, int $now): bool
    {
        $key = self::makeKey($email, $ip);
        $this->prune($key, $now);

        return count($this->attempts[$key] ?? []) >= $this->maxAttempts;
    }

    public function recordFailure(string $email, string $ip, int $now): int
    {
        $key = self::makeKey($email, $ip);
        $this->prune($key, $now);
        $this->attempts[$key][] = $now;

        return max(0, $this->maxAttempts - count($this->attempts[$key]));
    }

    public function clear(string $email, string $ip): void
    {
        unset($this->attempts[self::makeKey($email, $ip)]);
    }

    public function retryAfterSeconds(string $email, string $ip, int $now): int
    {
        $key = self::makeKey($email, $ip);
        $this->prune($key, $now);
        $hits = $this->attempts[$key] ?? [];
        if (count($hits) < $this->maxAttempts) {
            return 0;
        }
        $oldest = min($hits);

        return max(0, ($oldest + $this->windowSeconds) - $now);
    }

    private function prune(string $key, int $now): void
    {
        if (! isset($this->attempts[$key])) {
            return;
        }
        $cutoff = $now - $this->windowSeconds;
        $this->attempts[$key] = array_values(array_filter(
            $this->attempts[$key],
            static fn (int $ts): bool => $ts > $cutoff,
        ));
    }
}
