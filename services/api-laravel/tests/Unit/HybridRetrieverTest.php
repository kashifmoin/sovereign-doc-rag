<?php

declare(strict_types=1);

namespace Tests\Unit;

use App\Rag\Chunk;
use App\Rag\DocumentRecord;
use App\Rag\HybridRetriever;
use PHPUnit\Framework\TestCase;

final class HybridRetrieverTest extends TestCase
{
    public function testBuildPgVectorSqlPreFiltersClearanceAndCategory(): void
    {
        $retriever = new HybridRetriever();
        $plan = $retriever->buildPgVectorSql(['general', 'internal'], 10, 'hr-policy');

        self::assertStringContainsString('c.clearance_level IN (:clr_0, :clr_1)', $plan['sql']);
        self::assertStringContainsString('d.clearance_level IN (:clr_0, :clr_1)', $plan['sql']);
        self::assertStringContainsString('d.category = :category', $plan['sql']);
        self::assertSame('general', $plan['bindings']['clr_0']);
        self::assertSame('internal', $plan['bindings']['clr_1']);
        self::assertSame('hr-policy', $plan['bindings']['category']);
        self::assertSame(10, $plan['bindings']['limit']);
    }

    public function testRankStrictlyExcludesChunksAboveUserClearance(): void
    {
        $retriever = new HybridRetriever();
        $docs = [
            'doc-pub' => new DocumentRecord('doc-pub', 'Hybrid Work Policy v2', 'hr', 'internal', 'active'),
            'doc-sec' => new DocumentRecord('doc-sec', 'Executive Compensation Memo', 'hr', 'confidential', 'active'),
        ];
        $chunks = [
            new Chunk('c1', 'doc-pub', 1, 'internal', 'Article 5 defines hybrid work days.', 'Article 5', ['5'], [0.9, 0.1, 0.0]),
            new Chunk('c2', 'doc-sec', 1, 'confidential', 'Article 5 defines hybrid executive bonus.', 'Article 5', ['5'], [1.0, 0.0, 0.0]),
        ];

        $results = $retriever->rank('Article 5 hybrid', $chunks, $docs, [1.0, 0.0, 0.0], 'internal', 5);
        self::assertCount(1, $results);
        self::assertSame('c1', $results[0]['chunk']->id);
    }

    public function testRankBalancesSupersededAndActiveVersions(): void
    {
        $retriever = new HybridRetriever();
        $docs = [
            'old' => new DocumentRecord('old', 'Work Policy v1', 'hr', 'internal', 'superseded', 'new'),
            'new' => new DocumentRecord('new', 'Work Policy v2', 'hr', 'internal', 'active'),
        ];
        $chunks = [
            new Chunk('n1', 'new', 1, 'internal', 'Article 7 allows 3 remote days weekly.', 'Article 7', ['7'], [0.95, 0.1]),
            new Chunk('n2', 'new', 2, 'internal', 'Article 7 requires core hours 10-15.', 'Article 7', ['7'], [0.94, 0.1]),
            new Chunk('o1', 'old', 1, 'internal', 'Article 7 allowed 1 remote day weekly.', 'Article 7', ['7'], [0.60, 0.2]),
        ];

        $results = $retriever->rank('Article 7 remote days', $chunks, $docs, [1.0, 0.0], 'internal', 2);
        $statuses = array_map(static fn (array $r): string => $r['document']->versionStatus, $results);

        self::assertContains('active', $statuses);
        self::assertContains('superseded', $statuses);
    }

    public function testRankFallsBackToLexicalWhenQueryEmbeddingIsEmpty(): void
    {
        $retriever = new HybridRetriever();
        $docs = [
            'd1' => new DocumentRecord('d1', 'دليل العمل الهجين', 'hr', 'general', 'active'),
        ];
        $chunks = [
            new Chunk('c1', 'd1', 4, 'general', 'المادة 9 تنظم الإجازة السنوية للموظفين.', 'المادة 9', ['9'], []),
        ];

        $results = $retriever->rank('الماده ٩ الاجازه السنويه', $chunks, $docs, [], 'general', 5);
        self::assertCount(1, $results);
        self::assertGreaterThan(0.5, $results[0]['score']);
    }
}
