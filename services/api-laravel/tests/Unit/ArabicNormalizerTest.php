<?php

declare(strict_types=1);

namespace Tests\Unit;

use App\Support\ArabicNormalizer;
use PHPUnit\Framework\TestCase;

final class ArabicNormalizerTest extends TestCase
{
    public function testNormalizesEasternArabicDigits(): void
    {
        self::assertSame('المادة 14 فقرة 23', ArabicNormalizer::normalizeDigits('المادة ١٤ فقرة ٢٣'));
        self::assertSame('Section 09', ArabicNormalizer::normalizeDigits('Section ۰۹'));
    }

    public function testFoldsArabicVariantsAndDiacritics(): void
    {
        $withMarks = ArabicNormalizer::foldForSearch('الإجازةُ السَّنويّةٌ');
        $plain = ArabicNormalizer::foldForSearch('الاجازه السنويه');
        self::assertSame($plain, $withMarks);
    }

    public function testExtractsBilingualArticleNumbersWithoutDuplicates(): void
    {
        $text = 'See Article 12, Sec. 4, المادة رقم ١٤, والبند 7, and again Article 12.';
        self::assertSame(['12', '4', '14', '7'], ArabicNormalizer::extractArticleNumbers($text));
    }

    public function testExtractsDeduplicatedSearchTermsAndDropsStopwords(): void
    {
        $terms = ArabicNormalizer::extractSearchTerms('The hybrid work policy and سياسة العمل الهجين policy');
        self::assertContains('hybrid', $terms);
        self::assertContains('سياسه', $terms);
        self::assertContains('العمل', $terms);
        self::assertNotContains('the', $terms);
        self::assertCount(1, array_keys($terms, 'policy', true));
    }
}
