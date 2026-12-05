"""Small helpers that more than one agent needs."""
from __future__ import annotations

from app.core.text import tokens
from app.schemas import ProductCore


def product_name(core: ProductCore) -> str:
    """The name to search for: the title, with the brand in front only when the title lacks it."""
    if core.brand and not tokens(core.brand) <= tokens(core.title):
        return f"{core.brand} {core.title}"
    return core.title
