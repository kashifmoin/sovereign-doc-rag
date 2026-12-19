from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Arabic-Indic (٠-٩) and Extended Arabic-Indic (۰-۹) digits -> ASCII 0-9
_DIGIT_TRANSLATION = str.maketrans(
    "٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹",
    "01234567890123456789",
)

# Arabic diacritics (tashkeel), superscript Alef, and tatweel (kashida)
_ARABIC_DIACRITICS_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u0640]")

# Matches English or Arabic clause/article references (folded form: ة -> ه).
_ARTICLE_REF_RE = re.compile(
    r"(?:\b(?:article|art\.?|section|sec\.?|clause)\s*(\d{1,4})\b|"
    r"(?:الماده|ماده|البند|بند|القسم|قسم)\s*(?:رقم\s*)?(\d{1,4}))",
    re.IGNORECASE,
)

# Heading detector for preserving section hints on chunks
_HEADING_RE = re.compile(
    r"^(?:(?:article|section|chapter|clause)\s+\d+.*|"
    r"(?:المادة|الماده|البند|القسم|الفصل)\s+(?:رقم\s*)?\d+.*|"
    r"\d+(?:\.\d+)*\s+[A-Z\u0600-\u06FF].{2,80})$",
    re.IGNORECASE,
)

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "are",
        "but",
        "not",
        "you",
        "all",
        "can",
        "had",
        "her",
        "was",
        "one",
        "our",
        "out",
        "with",
        "that",
        "this",
        "from",
        "have",
        "what",
        "when",
        "where",
        "which",
        "who",
        "how",
        "will",
        "shall",
        "into",
        "about",
        "under",
        "في",
        "من",
        "على",
        "إلى",
        "الى",
        "عن",
        "مع",
        "هذا",
        "هذه",
        "ذلك",
        "تلك",
        "التي",
        "الذي",
        "او",
        "أو",
        "ان",
        "أن",
    }
)


@dataclass(frozen=True, slots=True)
class TextChunk:
    chunk_index: int
    page_number: int
    content: str
    section_hint: str
    article_numbers: tuple[str, ...]


def normalize_digits(text: str) -> str:
    """Convert Eastern Arabic-Indic numerals into ASCII digits."""
    return text.translate(_DIGIT_TRANSLATION)


def clean_extracted_text(text: str) -> str:
    """Normalize Arabic Presentation Forms (NFKC) and whitespace while preserving line breaks."""
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    normalized = re.sub(r"[ \t]+\n", "\n", normalized)
    normalized = re.sub(r"[ \t]{2,}", " ", normalized)
    normalized = re.sub(r"\n{4,}", "\n\n\n", normalized)
    return normalized.strip()


def fold_for_search(text: str) -> str:
    """Case-fold and normalize Arabic orthographic variants for lexical matching."""
    value = clean_extracted_text(text).lower()
    value = normalize_digits(value)
    value = _ARABIC_DIACRITICS_RE.sub("", value)
    # Fold Alef variants (أ / إ / آ / ٱ -> ا), Teh Marbuta (ة -> ه), Alef Maksura (ى -> ي)
    value = re.sub(r"[أإآٱ]", "ا", value)
    value = value.replace("ة", "ه").replace("ى", "ي")
    value = value.replace("ؤ", "و").replace("ئ", "ي")
    return value


def extract_article_numbers(text: str) -> tuple[str, ...]:
    """Extract unique normalized article/section numbers referenced in English or Arabic text."""
    folded = fold_for_search(text)
    found: list[str] = []
    seen: set[str] = set()
    for match in _ARTICLE_REF_RE.finditer(folded):
        num = match.group(1) or match.group(2)
        if num and num not in seen:
            seen.add(num)
            found.append(num)
    return tuple(found)


def extract_search_terms(text: str, *, max_terms: int = 24) -> tuple[str, ...]:
    """Tokenize bilingual EN/AR text into deduplicated search terms."""
    folded = fold_for_search(text)
    tokens = re.findall(r"[a-z0-9\u0621-\u064A]{2,}", folded)
    result: list[str] = []
    seen: set[str] = set()
    for tok in tokens:
        if tok in _STOPWORDS or tok in seen:
            continue
        seen.add(tok)
        result.append(tok)
        if len(result) >= max_terms:
            break
    return tuple(result)


def detect_section_hint(text: str) -> str:
    """Return the first heading-like line in a chunk to aid citation UX."""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if 4 <= len(line) <= 140 and _HEADING_RE.match(line):
            return line
    return ""


def chunk_page_text(
    text: str,
    *,
    page_number: int,
    chunk_size: int = 1100,
    overlap: int = 200,
    start_index: int = 0,
) -> list[TextChunk]:
    """Split a page into overlapping sentence/paragraph-friendly chunks with metadata."""
    cleaned = clean_extracted_text(text)
    if not cleaned:
        return []
    if overlap >= chunk_size:
        raise ValueError("chunk overlap must be strictly smaller than chunk_size")

    chunks: list[TextChunk] = []
    cursor = 0
    length = len(cleaned)
    idx = start_index
    last_hint = detect_section_hint(cleaned)

    while cursor < length:
        end = min(cursor + chunk_size, length)
        if end < length:
            # Prefer snapping to paragraph break, newline, or sentence end inside the tail window.
            floor = cursor + max(1, chunk_size // 2)
            for delim in ("\n\n", "\n", ". ", "؟ ", "! "):
                pos = cleaned.rfind(delim, floor, end)
                if pos != -1:
                    end = pos + len(delim.rstrip())
                    break

        segment = cleaned[cursor:end].strip()
        if segment:
            hint = detect_section_hint(segment) or last_hint
            if hint:
                last_hint = hint
            chunks.append(
                TextChunk(
                    chunk_index=idx,
                    page_number=page_number,
                    content=segment,
                    section_hint=hint[:200],
                    article_numbers=extract_article_numbers(segment),
                )
            )
            idx += 1

        if end >= length:
            break
        cursor = max(cursor + 1, end - overlap)

    return chunks


def estimate_ocr_quality(text: str) -> float:
    """Estimate extracted text legibility on a 0..100 scale without external models."""
    cleaned = clean_extracted_text(text)
    if not cleaned:
        return 0.0

    non_ws = [ch for ch in cleaned if not ch.isspace()]
    if not non_ws:
        return 0.0

    total = len(non_ws)
    alnum_count = sum(1 for ch in non_ws if ch.isalnum())
    punct_count = sum(1 for ch in non_ws if ch in ".,;:!?()-/\"'«»%")
    ratio_alnum = alnum_count / total
    ratio_valid = (alnum_count + punct_count) / total

    if alnum_count == 0:
        return round(max(0.0, ratio_valid * 15.0), 2)

    words = cleaned.split()
    replacement_penalty = cleaned.count("\ufffd") / total
    avg_word_len = sum(len(w) for w in words) / max(1, len(words))
    # Typical EN/AR word length sits around 3..9 characters; extreme fragmentation hurts OCR score.
    length_score = 1.0 if 2.5 <= avg_word_len <= 10.5 else 0.72
    density_bonus = min(1.0, total / 150.0)

    raw = (
        0.55 * ratio_alnum
        + 0.15 * ratio_valid
        + 0.15 * length_score
        + 0.15 * density_bonus
    ) * 100.0
    score = raw - (replacement_penalty * 150.0)
    return round(max(0.0, min(100.0, score)), 2)
