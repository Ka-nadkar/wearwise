"""Specs agent: materials, sizes and care, copied from the product page and checked against it.

Gemini copies the specifications it finds in the page text. Plain code keeps an item only when the
page really contains it: a material needs its percentage on the page, a size must stand alone as
printed, and an invented care instruction never reaches the user.
"""
from __future__ import annotations

import re
from collections.abc import Iterable

from app.agents.common import system_prompt
from app.clients.base import LLMClient
from app.core.text import fold, is_grounded
from app.llm_schemas import SpecExtraction
from app.schemas import ProductCore, SpecsPanel

MAX_MATERIALS = 6
MAX_CARE = 6
MAX_FEATURES = 8
MAX_SIZES = 20
MAX_ITEM_CHARS = 100
MAX_VALUE_CHARS = 80
MAX_SIZE_CHARS = 16

SYSTEM = system_prompt(
    "You copy the specifications of one fashion product from the text of its web page. "
    "Use only the text you are given and copy each item as the page prints it, in the page's own "
    "language. Never guess: when the page does not say, leave a list empty and a value null."
)

NOTHING_FOUND = "The page does not list materials, sizes or care details that I could verify."

# "Size" in the languages shops are most likely to use. The text is folded first, so no accents.
_SIZE_WORD = re.compile(r"\b(?:sizes?|gro(?:ss|ß)e[n]?|groesse[n]?|tailles?|tallas?|tagli[ae]|maat|maten)\b")


def build_prompt(core: ProductCore, text: str) -> str:
    return f"""Product: {core.title}

Copy this product's specifications from the page text below.
- materials: the fabric or material composition, for example "98% cotton".
- sizes: the sizes the page offers for selection, for example "S", "M", "42".
- care: washing and care instructions.
- fit: the fit or cut if the page names one, for example "Slim fit".
- origin: where the product was made, if the page says so.
- features: other construction details worth knowing (pockets, closure, lining, sole). No marketing slogans.

PAGE TEXT:
{text}"""


def _clean(value: str | None, limit: int) -> str:
    return re.sub(r"\s+", " ", value or "").strip()[:limit]


def _grounded_items(items: Iterable[str], text: str, limit: int) -> list[str]:
    """Keep the items the page supports, without repeats, up to ``limit``."""
    kept: list[str] = []
    seen: set[str] = set()
    for item in items:
        cleaned = _clean(item, MAX_ITEM_CHARS)
        key = fold(cleaned)
        if not key or key in seen or not is_grounded(cleaned, text):
            continue
        seen.add(key)
        kept.append(cleaned)
        if len(kept) == limit:
            break
    return kept


def _grounded_value(value: str | None, text: str) -> str | None:
    cleaned = _clean(value, MAX_VALUE_CHARS)
    return cleaned if cleaned and is_grounded(cleaned, text) else None


def _size_is_listed(size: str, text: str) -> bool:
    """Is ``size`` printed on the page as a word of its own?

    The match is case-sensitive and bounded, because "S" is inside "Shoes", "42" is inside
    "42.5", and the "S" of "MEN'S" is a possessive, not a size. The shared ``is_grounded`` cannot
    tell, since it treats a single letter as noise.
    """
    body = re.escape(size)
    if re.fullmatch(r"\d+(?:[.,]\d)?", size):  # a number such as 42 or 10.5
        pattern = rf"(?<![\w.,'’]){body}(?!\w|[.,]\d)"
    else:
        pattern = rf"(?<![A-Za-z0-9'’]){body}(?![A-Za-z0-9])"
    return re.search(pattern, text) is not None


def verify_sizes(sizes: Iterable[str], text: str) -> list[str]:
    """Keep the sizes printed on the page. A page that never mentions sizes has none to offer."""
    if not _SIZE_WORD.search(fold(text)):
        return []
    kept: list[str] = []
    for size in sizes:
        cleaned = _clean(size, MAX_SIZE_CHARS)
        if cleaned and cleaned not in kept and _size_is_listed(cleaned, text):
            kept.append(cleaned)
        if len(kept) == MAX_SIZES:
            break
    return kept


def verify_specs(text: str, extraction: SpecExtraction) -> SpecsPanel:
    """Build the panel from the items the page text supports."""
    panel = SpecsPanel(
        status="ok",
        materials=_grounded_items(extraction.materials, text, MAX_MATERIALS),
        sizes=verify_sizes(extraction.sizes, text),
        care=_grounded_items(extraction.care, text, MAX_CARE),
        fit=_grounded_value(extraction.fit, text),
        origin=_grounded_value(extraction.origin, text),
        features=_grounded_items(extraction.features, text, MAX_FEATURES),
    )
    found = (panel.materials, panel.sizes, panel.care, panel.fit, panel.origin, panel.features)
    if not any(found):
        return SpecsPanel(status="insufficient_data", message=NOTHING_FOUND)
    return panel


async def run_specs(core: ProductCore, page_text: str, llm: LLMClient) -> SpecsPanel:
    """Read the specifications off the product page. No search is needed: the page itself is the source.

    That is the pasted page, or the page the product was identified from when the shop's own page
    could not be read; the panel then names it.
    """
    answer = await llm.generate(
        task="specs", subject=core.url, system=SYSTEM, prompt=build_prompt(core, page_text), schema=SpecExtraction
    )
    panel = verify_specs(page_text, answer)
    if panel.status == "ok" and core.identified_from:
        panel.source_url = core.identified_from
    return panel
