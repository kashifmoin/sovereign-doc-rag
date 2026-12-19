<?php

declare(strict_types=1);

namespace App\Security;

use InvalidArgumentException;

final class ClearancePolicy
{
    /** Ordered from lowest to highest sensitivity. */
    private const RANKS = [
        'general' => 1,
        'internal' => 2,
        'restricted' => 3,
        'confidential' => 4,
    ];

    /** @var list<string> */
    private const ALLOWED_ROLES = ['admin', 'analyst', 'reader'];

    public static function assertValidClearance(string $level): void
    {
        if (! isset(self::RANKS[$level])) {
            throw new InvalidArgumentException("Unknown clearance level: {$level}");
        }
    }

    public static function rankOf(string $level): int
    {
        self::assertValidClearance($level);

        return self::RANKS[$level];
    }

    /**
     * Return every clearance tier the user is allowed to retrieve (fail-closed).
     *
     * @return list<string>
     */
    public static function allowedLevelsFor(string $maxClearance): array
    {
        $maxRank = self::rankOf($maxClearance);
        $allowed = [];
        foreach (self::RANKS as $level => $rank) {
            if ($rank <= $maxRank) {
                $allowed[] = $level;
            }
        }

        return $allowed;
    }

    public static function canAccessDocument(string $userMaxClearance, string $documentClearance, bool $userIsActive): bool
    {
        if (! $userIsActive) {
            return false;
        }
        if (! isset(self::RANKS[$userMaxClearance], self::RANKS[$documentClearance])) {
            return false;
        }

        return self::RANKS[$documentClearance] <= self::RANKS[$userMaxClearance];
    }

    /**
     * Private user chats remain strictly owned by their author; admins read aggregates only.
     */
    public static function canReadPrivateQuery(string $actorUserId, string $queryOwnerId, bool $actorIsActive): bool
    {
        if (! $actorIsActive || $actorUserId === '' || $queryOwnerId === '') {
            return false;
        }

        return hash_equals($queryOwnerId, $actorUserId);
    }

    public static function canManageVault(string $role, bool $userIsActive): bool
    {
        if (! $userIsActive || ! in_array($role, self::ALLOWED_ROLES, true)) {
            return false;
        }

        return $role === 'admin';
    }
}
