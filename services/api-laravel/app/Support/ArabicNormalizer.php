<?php

declare(strict_types=1);

namespace App\Support;

final class ArabicNormalizer
{
    /** @var array<string, string> */
    private const DIGIT_MAP = [
        '٠' => '0', '١' => '1', '٢' => '2', '٣' => '3', '٤' => '4',
        '٥' => '5', '٦' => '6', '٧' => '7', '٨' => '8', '٩' => '9',
        '۰' => '0', '۱' => '1', '۲' => '2', '۳' => '3', '۴' => '4',
        '۵' => '5', '۶' => '6', '۷' => '7', '۸' => '8', '۹' => '9',
    ];

    /** @var array<string, true> */
    private const STOPWORDS = [
        'the' => true, 'and' => true, 'for' => true, 'are' => true, 'but' => true,
        'not' => true, 'you' => true, 'all' => true, 'can' => true, 'with' => true,
        'that' => true, 'this' => true, 'from' => true, 'have' => true, 'what' => true,
        'when' => true, 'where' => true, 'which' => true, 'how' => true, 'will' => true,
        'shall' => true, 'under' => true, 'into' => true, 'about' => true,
        'في' => true, 'من' => true, 'على' => true, 'الي' => true, 'عن' => true,
        'مع' => true, 'هذا' => true, 'هذه' => true, 'ذلك' => true, 'تلك' => true,
        'التي' => true, 'الذي' => true, 'او' => true, 'ان' => true,
    ];

    public static function normalizeDigits(string $text): string
    {
        return strtr($text, self::DIGIT_MAP);
    }

    public static function foldForSearch(string $text): string
    {
        $value = mb_strtolower($text, 'UTF-8');
        $value = self::normalizeDigits($value);
        // Strip Arabic diacritics (tashkeel), superscript Alef, and tatweel
        $value = (string) preg_replace('/[\x{0610}-\x{061A}\x{064B}-\x{065F}\x{0670}\x{0640}]/u', '', $value);
        // Fold Alef variants, Teh Marbuta, Alef Maksura, Hamza carriers
        $value = (string) preg_replace('/[أإآٱ]/u', 'ا', $value);
        $value = str_replace(['ة', 'ى', 'ؤ', 'ئ'], ['ه', 'ي', 'و', 'ي'], $value);
        $value = (string) preg_replace('/\s+/u', ' ', $value);

        return trim($value);
    }

    /**
     * Extract unique English or Arabic article/section numbers (e.g. "Article 12", "المادة ١٤").
     *
     * @return list<string>
     */
    public static function extractArticleNumbers(string $text): array
    {
        $folded = self::foldForSearch($text);
        $matches = [];
        $pattern = '/(?:\b(?:article|art\.?|section|sec\.?|clause)\s*(\d{1,4})\b|(?:الماده|ماده|البند|بند|القسم|قسم)\s*(?:رقم\s*)?(\d{1,4}))/iu';
        if (preg_match_all($pattern, $folded, $matches, PREG_SET_ORDER) === false) {
            return [];
        }

        $found = [];
        $seen = [];
        foreach ($matches as $row) {
            $num = ($row[1] ?? '') !== '' ? $row[1] : ($row[2] ?? '');
            if ($num !== '' && ! isset($seen[$num])) {
                $seen[$num] = true;
                $found[] = $num;
            }
        }

        return $found;
    }

    /**
     * Tokenize bilingual EN/AR text into deduplicated search terms.
     *
     * @return list<string>
     */
    public static function extractSearchTerms(string $text, int $maxTerms = 24): array
    {
        $folded = self::foldForSearch($text);
        $matches = [];
        if (preg_match_all('/[a-z0-9\x{0621}-\x{064A}]{2,}/u', $folded, $matches) === false) {
            return [];
        }

        $terms = [];
        $seen = [];
        foreach ($matches[0] as $token) {
            if (isset(self::STOPWORDS[$token]) || isset($seen[$token])) {
                continue;
            }
            $seen[$token] = true;
            $terms[] = $token;
            if (count($terms) >= $maxTerms) {
                break;
            }
        }

        return $terms;
    }
}
