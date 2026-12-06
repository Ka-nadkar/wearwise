"""Resolver: turn a pasted link into verified facts about one product.

Tavily reads the page, Gemini proposes the product facts, and this module keeps only what the
page text itself supports. The price is the clearest case: it is believed only when the amount
Gemini read is also found in the page.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from app import limits
from app.agents.common import system_prompt
from app.clients.base import LLMClient, SearchClient
from app.core.pricing import parse_price, price_in_text
from app.core.text import alnum, fold, is_grounded
from app.core.urls import hostname
from app.llm_schemas import ProductExtraction
from app.schemas import ProductCore

SYSTEM = system_prompt(
    "You extract facts about one fashion product from the text of a web page. "
    "Use only the text you are given. Never guess: when a fact is not on the page, answer null. "
    "Copy names and values exactly as the page prints them, in the page's own language."
)

UNREADABLE = "I could not read that page. Some shops block automated readers, so try the link of another product page."
NOT_A_PRODUCT = "That page does not look like a single product page. Paste the link of one product."
NAME_NOT_CONFIRMED = "I could not confirm the product name on that page, so I will not guess. Try another link."


class ResolveError(Exception):
    """The link cannot be turned into a product. The message is safe to show to the user."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class PageUnreadable(ResolveError):
    """The page could not be read at all, so nothing is known about it beyond its link."""


@dataclass(frozen=True)
class ResolvedProduct:
    core: ProductCore
    page_text: str  # the text every fact was checked against; the specs agent reads it too


class ProposedDetails(Protocol):
    """The details every product proposal carries, whichever step asked for it."""

    brand: str | None
    category: str | None
    color: str | None
    sku: str | None


def build_prompt(url: str, text: str) -> str:
    return f"""Page URL: {url}

Fill in the schema for the ONE product this page sells.
- is_product_page: true only when the page sells one specific product. Category pages, search results and articles are false.
- title: the product name as printed, without the shop name.
- brand: the brand as printed on the page.
- category: a short English product type, for example "denim jacket" or "running shoes".
- color: the colour of the shown variant, as printed.
- sku: the style, model or article code printed on the page. Not an order number or barcode.
- price_text: the CURRENT price exactly as printed, including the currency sign. Ignore crossed-out and "from" prices.
- image_url: the main product image address, only if it appears in the text below.

PAGE TEXT:
{text}"""


_IMAGE_EXTENSION = re.compile(r"\.(?:jpe?g|png|webp|avif)(?:$|[?#])", re.IGNORECASE)
_NOT_A_PRODUCT_IMAGE = re.compile(
    r"logo|icon|sprite|badge|banner|favicon|avatar|payment|flag|promo|flyout|campaign|newsletter|placeholder", re.IGNORECASE
)  # the shop's own decoration: header menus, promotions and the like


def clean_value(value: str | None, limit: int) -> str | None:
    """A proposed value on one line, cut to ``limit`` characters; None when nothing is left."""
    cleaned = re.sub(r"\s+", " ", value or "").strip()
    return cleaned[:limit] or None


def pick_image(proposed: str | None, images: tuple[str, ...], text: str) -> str | None:
    """Use the image Gemini named only if the page shows it, else the first image that looks like a photo."""

    def usable(url: str) -> bool:
        return url.startswith(("http://", "https://")) and len(url) <= 600

    if proposed and usable(proposed) and (proposed in images or proposed in text):
        return proposed
    for url in images:
        if usable(url) and _IMAGE_EXTENSION.search(url) and not _NOT_A_PRODUCT_IMAGE.search(url):
            return url
    return None


def checked_details(url: str, proposal: ProposedDetails, text: str) -> dict[str, str | None]:
    """Brand, category, colour and style code of a proposal, each kept only when ``text`` supports it.

    A brand also counts when it is the shop itself (adidas on adidas.com), because brand shops
    rarely print their own name next to the product.
    """
    brand = clean_value(proposal.brand, 60)
    if brand and not (is_grounded(brand, text) or fold(brand).replace(" ", "") in hostname(url)):
        brand = None
    color = clean_value(proposal.color, 40)
    if color and not is_grounded(color, text):
        color = None
    sku = clean_value(proposal.sku, 40)
    if sku and not (len(alnum(sku)) >= 4 and alnum(sku) in alnum(text)):
        sku = None
    return {"brand": brand, "category": clean_value(proposal.category, 60), "color": color, "sku": sku}


def verify_extraction(url: str, proposal: ProductExtraction, text: str, images: tuple[str, ...] = ()) -> ProductCore:
    """Keep only the proposed facts the page supports.

    Raises:
        ResolveError: when the page is not a single product page or its name cannot be confirmed.
    """
    title = clean_value(proposal.title, 160)
    if not proposal.is_product_page or not title:
        raise ResolveError(NOT_A_PRODUCT)
    if not is_grounded(title, text, min_overlap=0.6):
        raise ResolveError(NAME_NOT_CONFIRMED)

    price = parse_price(proposal.price_text)
    verified = price is not None and price_in_text(price, text)
    return ProductCore(
        url=url,
        retailer=hostname(url),
        title=title,
        **checked_details(url, proposal, text),
        price=float(price.amount) if price and verified else None,
        currency=price.currency if price and verified else None,
        price_verified=verified,
        image_url=pick_image(proposal.image_url, images, text),
    )


async def resolve_product(url: str, search: SearchClient, llm: LLMClient) -> ResolvedProduct:
    """Read the page behind ``url`` and return the verified product facts and the text they came from.

    Raises:
        PageUnreadable: when the page cannot be read.
        ResolveError: when it was read but shows no single product that can be confirmed.
    """
    pages = await search.extract([url])
    page = pages.get(url)
    if page is None or len(page.text.strip()) < limits.MIN_PAGE_CHARS:
        raise PageUnreadable(UNREADABLE)
    text = page.text[: limits.ORIGIN_TEXT_CHARS]
    proposal = await llm.generate(
        task="resolve", subject=url, system=SYSTEM, prompt=build_prompt(url, text), schema=ProductExtraction
    )
    return ResolvedProduct(core=verify_extraction(url, proposal, text, page.images), page_text=text)
