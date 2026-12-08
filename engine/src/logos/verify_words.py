from __future__ import annotations

import re
import unicodedata

from .models import WordReport
from .util import dehyphenate, word_tokens

_MATH_PATTERNS = [
    re.compile(r"\$\$.*?\$\$", re.DOTALL),
    re.compile(r"(?<!\$)\$(?!\$).*?(?<!\$)\$(?!\$)", re.DOTALL),
    re.compile(r"\\\[.*?\\\]", re.DOTALL),
    re.compile(r"\\\(.*?\\\)", re.DOTALL),
]
_CODE_PATTERNS = [
    re.compile(r"```.*?```", re.DOTALL),
    re.compile(r"`[^`\n]+`"),
]
_IGNORED_MARKUP = re.compile(r"\[\[[^\]\n]{1,300}\]\]|!?\[[^\]\n]{0,300}\]\([^)\n]{0,1000}\)")


def strip_math_and_code(markdown: str) -> str:
    text = markdown
    for pattern in _CODE_PATTERNS + _MATH_PATTERNS:
        text = pattern.sub(" ", text)
    text = _IGNORED_MARKUP.sub(" ", text)
    return text


def count_formulas(markdown: str) -> int:
    count = 0
    for pattern in _MATH_PATTERNS[:2]:
        count += len(pattern.findall(markdown))
    return count


def _fuzzy_token_match(source: str, target_set: set[str]) -> bool:
    if source in target_set:
        return True
    # PDF text layers sometimes drop ligature glyphs entirely: "aerma"
    # instead of "afferma", "graco" instead of "grafico".
    for ligature in ("ffi", "ffl", "ff", "fi", "fl", "st"):
        for position in range(len(source) + 1):
            if source[:position] + ligature + source[position:] in target_set:
                return True
    return False


def compare_page(
    *,
    page: int,
    source_text: str,
    markdown: str,
    has_text_layer: bool = True,
    max_examples: int = 20,
) -> WordReport:
    source = dehyphenate(source_text)
    prose = strip_math_and_code(markdown)
    source_words = word_tokens(source)
    markdown_words = word_tokens(prose)
    target_set = set(markdown_words)
    source_set = set(source_words)

    matched_source = [word for word in source_words if _fuzzy_token_match(word, target_set)]
    matched_markdown = [word for word in markdown_words if _fuzzy_token_match(word, source_set)]
    matched = len(matched_source)
    coverage = matched / max(1, len(source_words))
    precision = len(matched_markdown) / max(1, len(markdown_words))
    missing = [word for word in source_words if not _fuzzy_token_match(word, target_set)]
    extra = [word for word in markdown_words if not _fuzzy_token_match(word, source_set)]
    return WordReport(
        page=page,
        has_text_layer=has_text_layer,
        source_words=len(source_words),
        transcribed_words=len(markdown_words),
        matched=matched,
        coverage=round(coverage, 4),
        precision=round(precision, 4),
        missing=missing[:max_examples],
        extra=extra[:max_examples],
        formula_count=count_formulas(markdown),
    )


def normalize_for_compare(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"\s+", " ", text).strip()
