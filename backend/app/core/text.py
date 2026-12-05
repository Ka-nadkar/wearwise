"""Text helpers shared by the verification code.

They answer one question over and over: "is this claim really supported by this source text?".
All functions are pure and deterministic, so they are cheap to test.
"""
from __future__ import annotations

import re
import unicodedata

_WORD = re.compile(r"[a-z0-9]+")

# Words that say nothing about product identity. The list is short on purpose and includes a
# few German and French shop words, because retailer pages are not always in English.
# Gender words (men, women, ...) are NOT stop words: "Men's 501" and "Women's 501" differ.
STOPWORDS = frozenset(
    """
    a an and the of for with in on to by at from or as is are be this that these those it its
    new online buy shop shopping store official sale free delivery shipping returns
    de la le les du des und der die das fur mit von
    """.split()
)


def fold(text: str | None) -> str:
    """Lower-case a text, strip accents and collapse all whitespace to single spaces."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    stripped = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", stripped.lower().replace(" ", " ")).strip()


def tokens(text: str | None, *, keep_stopwords: bool = False) -> set[str]:
    """Split a text into the set of its meaningful lower-case words and numbers.

    Single letters are dropped (they are mostly the "s" of "Levi's"), but single digits are kept
    because they matter in names such as "Air Force 1".
    """
    result: set[str] = set()
    for word in _WORD.findall(fold(text)):
        if word in STOPWORDS and not keep_stopwords:
            continue
        if len(word) == 1 and not word.isdigit():
            continue
        result.add(word)
    return result


def alnum(text: str | None) -> str:
    """Keep only lower-case letters and digits, so "CW2288-111" and "cw2288 111" compare equal."""
    return re.sub(r"[^a-z0-9]", "", fold(text))


def is_grounded(claim: str, source: str, *, min_overlap: float = 0.8) -> bool:
    """Return True when ``claim`` is supported by ``source``.

    A claim is supported when it appears verbatim (ignoring case, accents and spacing), or when
    every number in it and at least ``min_overlap`` of its other words appear in the source.
    Used for specifications such as "98% cotton" or "Machine wash cold".
    """
    folded_claim = fold(claim)
    if not folded_claim:
        return False
    if folded_claim in fold(source):
        return True
    claim_tokens = tokens(claim)
    if not claim_tokens:
        return False
    source_tokens = tokens(source, keep_stopwords=True)
    numbers = {t for t in claim_tokens if t.isdigit()}
    if not numbers <= source_tokens:
        return False
    words = claim_tokens - numbers
    if not words:
        return True
    return len(words & source_tokens) / len(words) >= min_overlap


def _squash(text: str) -> str:
    """Fold a text and replace punctuation by spaces, for forgiving quote comparison."""
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", fold(text))).strip()


def quote_supported(quote: str, source: str, *, min_words: int = 4, min_coverage: float = 0.8) -> bool:
    """Return True when a quoted passage really comes from ``source``.

    The quote must appear verbatim once punctuation and case are ignored, or at least
    ``min_coverage`` of its consecutive word pairs must appear in the source. Word pairs, not
    single words, so a quote cannot be assembled from words scattered across the page.
    Used to check the evidence Gemini cites for each pro and con of a review summary.
    """
    squashed_quote = _squash(quote)
    if not squashed_quote:
        return False
    squashed_source = _squash(source)
    if squashed_quote in squashed_source:
        return True
    quote_words = squashed_quote.split()
    if len(quote_words) < min_words:
        return False
    source_words = squashed_source.split()
    quote_pairs = set(zip(quote_words, quote_words[1:]))
    source_pairs = set(zip(source_words, source_words[1:]))
    return len(quote_pairs & source_pairs) / len(quote_pairs) >= min_coverage


_MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MARKDOWN_IMAGE_URL = re.compile(r"!\[[^\]]*\]\(\s*(https?://[^)\s]+)")
_MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")


def markdown_image_urls(markdown: str | None, *, limit: int) -> list[str]:
    """The addresses of the pictures in a markdown page, in page order, each once, at most ``limit``.

    Read before ``clean_page_text`` removes the pictures. An extraction service does not always
    list a page's images separately, but they are always in the markdown.
    """
    return list(dict.fromkeys(_MARKDOWN_IMAGE_URL.findall(markdown or "")))[:limit]


def clean_page_text(markdown: str | None) -> str:
    """Turn a page that was extracted as markdown into plain text to read.

    Shop pages are mostly menus and photo galleries, and in markdown every photo and link carries a
    long address. Without them the product facts are a much larger share of the same few thousand
    characters. Images are dropped (their addresses travel separately), a link keeps only its
    label, lines holding nothing but markup disappear and runs of blank lines become one.
    """
    text = _MARKDOWN_LINK.sub(r"\1", _MARKDOWN_IMAGE.sub("", markdown or ""))
    lines: list[str] = []
    for raw in text.splitlines():
        line = re.sub(r"[ \t ]+", " ", raw).strip()
        if not re.search(r"\w", line):  # "*", "---", "|" and the like
            line = ""
        if line or (lines and lines[-1]):
            lines.append(line)
    return "\n".join(lines).strip()
