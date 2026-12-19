<?php

declare(strict_types=1);

namespace Tests\Unit;

use App\Security\ClearancePolicy;
use InvalidArgumentException;
use PHPUnit\Framework\TestCase;

final class ClearancePolicyTest extends TestCase
{
    public function testAllowedLevelsAreHierarchicalAndCumulative(): void
    {
        self::assertSame(['general'], ClearancePolicy::allowedLevelsFor('general'));
        self::assertSame(['general', 'internal'], ClearancePolicy::allowedLevelsFor('internal'));
        self::assertSame(['general', 'internal', 'restricted'], ClearancePolicy::allowedLevelsFor('restricted'));
        self::assertSame(
            ['general', 'internal', 'restricted', 'confidential'],
            ClearancePolicy::allowedLevelsFor('confidential'),
        );
    }

    public function testDocumentAccessFailsClosedForInactiveOrUnknownTiers(): void
    {
        self::assertTrue(ClearancePolicy::canAccessDocument('restricted', 'internal', true));
        self::assertFalse(ClearancePolicy::canAccessDocument('internal', 'restricted', true));
        self::assertFalse(ClearancePolicy::canAccessDocument('confidential', 'general', false));
        self::assertFalse(ClearancePolicy::canAccessDocument('unknown', 'general', true));
    }

    public function testPrivateQueriesAreStrictlyOwnerScoped(): void
    {
        self::assertTrue(ClearancePolicy::canReadPrivateQuery('user-a', 'user-a', true));
        self::assertFalse(ClearancePolicy::canReadPrivateQuery('admin-id', 'user-a', true));
        self::assertFalse(ClearancePolicy::canReadPrivateQuery('user-a', 'user-a', false));
        self::assertFalse(ClearancePolicy::canReadPrivateQuery('', 'user-a', true));
    }

    public function testVaultManagementRequiresActiveAdmin(): void
    {
        self::assertTrue(ClearancePolicy::canManageVault('admin', true));
        self::assertFalse(ClearancePolicy::canManageVault('admin', false));
        self::assertFalse(ClearancePolicy::canManageVault('analyst', true));
        self::assertFalse(ClearancePolicy::canManageVault('reader', true));
        self::assertFalse(ClearancePolicy::canManageVault('superadmin', true));
    }

    public function testInvalidClearanceThrowsException(): void
    {
        $this->expectException(InvalidArgumentException::class);
        ClearancePolicy::allowedLevelsFor('top-secret');
    }
}
