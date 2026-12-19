from __future__ import annotations

import unittest

from app.text_normalizer import (
    chunk_page_text,
    clean_extracted_text,
    detect_section_hint,
    estimate_ocr_quality,
    extract_article_numbers,
    extract_search_terms,
    fold_for_search,
    normalize_digits,
)


class TextNormalizerTests(unittest.TestCase):
    def test_normalizes_arabic_presentation_forms_and_whitespace(self) -> None:
        raw = "  \ufee1\ufeae\ufea3\ufe92\ufe8e  \r\n\r\n\r\n\r\nLine\x00two\t  "
        cleaned = clean_extracted_text(raw)
        self.assertNotIn("\x00", cleaned)
        self.assertNotIn("\r", cleaned)
        self.assertIn("مرحبا", cleaned)
        self.assertTrue(cleaned.endswith("Linetwo"))

    def test_normalizes_eastern_arabic_digits(self) -> None:
        self.assertEqual(normalize_digits("المادة ١٤ فقرة ٢٣"), "المادة 14 فقرة 23")
        self.assertEqual(normalize_digits("Section ۰۹"), "Section 09")

    def test_folds_arabic_variants_and_diacritics(self) -> None:
        a = fold_for_search("الإجازةُ السَّنويّةٌ")
        b = fold_for_search("الاجازه السنويه")
        self.assertEqual(a, b)

    def test_extracts_bilingual_article_numbers(self) -> None:
        text = "Under Article 12 and Section 4, see also المادة رقم ١٤ والبند 7 (Article 12)."
        self.assertEqual(extract_article_numbers(text), ("12", "4", "14", "7"))

    def test_extracts_deduplicated_bilingual_terms(self) -> None:
        terms = extract_search_terms("The remote work policy and سياسة العمل عن بعد policy")
        self.assertIn("remote", terms)
        self.assertIn("سياسه", terms)
        self.assertIn("العمل", terms)
        self.assertNotIn("the", terms)
        self.assertEqual(terms.count("policy"), 1)

    def test_detects_bilingual_section_headings(self) -> None:
        self.assertEqual(
            detect_section_hint("Article 8 - Notice Period\nDetails"),
            "Article 8 - Notice Period",
        )
        self.assertEqual(
            detect_section_hint("المادة 9 - ساعات العمل\nتفاصيل"),
            "المادة 9 - ساعات العمل",
        )

    def test_chunks_with_overlap_and_preserves_metadata(self) -> None:
        paragraph = (
            "Article 15 - Annual Leave\n"
            + ("Employees receive paid annual leave under company policy. " * 12)
            + "\n\n"
            + "Article 16 - Carryover Limit\n"
            + ("Unused leave days may be carried into Q1 with manager approval. " * 12)
        )
        chunks = chunk_page_text(paragraph, page_number=3, chunk_size=500, overlap=100)
        self.assertGreaterEqual(len(chunks), 2)
        self.assertEqual(chunks[0].page_number, 3)
        self.assertEqual(chunks[0].chunk_index, 0)
        self.assertEqual(chunks[1].chunk_index, 1)
        self.assertIn("15", chunks[0].article_numbers)
        # Ensure overlap exists between adjacent chunk boundaries
        tail = chunks[0].content[-40:]
        self.assertTrue(any(word in chunks[1].content for word in tail.split()))

    def test_chunk_rejects_invalid_overlap(self) -> None:
        with self.assertRaises(ValueError):
            chunk_page_text("Short sample text.", page_number=1, chunk_size=200, overlap=200)

    def test_estimates_ocr_quality_sensibly(self) -> None:
        good = "Article 4 defines standard hybrid work scheduling and core collaboration hours." * 3
        corrupted = " ### @@@ *** |||  $$$ %%%"
        self.assertGreater(estimate_ocr_quality(good), 85.0)
        self.assertLess(estimate_ocr_quality(corrupted), 40.0)
        self.assertEqual(estimate_ocr_quality(""), 0.0)


if __name__ == "__main__":
    unittest.main()
