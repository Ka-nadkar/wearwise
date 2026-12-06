"""Identifier: find the product behind a link whose page cannot be read.

Some big shops turn page readers away, and some build the page in the browser, so a reader sees
only their menus. The link itself still says a lot: most product links carry the product's name
and its style or article code. The identifier searches the web for them, asks Gemini which of the
pages found shows this exact product, and then checks the answer like the resolver does. Every
fact must be printed on the page Gemini picked, and that page must carry the link's code or a name
that agrees with the link. Another shop's price is never passed off as the pasted shop's price.
"""
from __future__ import annotations

import asyncio
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app import limits
from app.agents.common import system_prompt
from app.agents.resolver import ResolveError, ResolvedProduct, checked_details, clean_value, pick_image
from app.clients.base import LLMClient, SearchClient, SearchHit
from app.core.pricing import parse_price, price_in_text
from app.core.text import alnum, fold, is_grounded, tokens
from app.core.urls import LinkClues, hostname, url_key
from app.llm_schemas import ProductIdentification
from app.schemas import ProductCore

NOT_FOUND = (
    "That shop's page did not show me the product, and I could not find it in other shops from its link either. "
    "Try the link of the same product at another shop."
)

SYSTEM = system_prompt(
    "You identify one fashion product from the text of web pages found for a product link. "
    "Use only the text you are given. Never guess: when a fact is not on the page you pick, answer null. "
    "Copy names and values exactly as that page prints them, in the page's own language."
)

MIN_NAME_WORDS = 3  # a link without a code needs at least this many name words to be worth a search


@dataclass(frozen=True)
class Candidate:
    """A page found on the web that may show the product behind the link."""

    url: str
    title: str
    text: str
    images: tuple[str, ...]
    own_page: bool  # the search engine's copy of the pasted page itself
    code_match: bool  # the page shows one of the link's codes
    name_overlap: float  # the share of the link's name words the page shows


def searchable(clues: LinkClues, *, page_was_read: bool) -> bool:
    """Is a link worth a search for its product?

    A code always is. Name words alone only are when the page could not be read at all: when it
    was read and Gemini found no product on it, the link is more likely a category page.
    """
    return bool(clues.codes) or (not page_was_read and len(clues.words) >= MIN_NAME_WORDS)


def search_queries(url: str, clues: LinkClues) -> list[str]:
    """The link itself, which finds pages about the same product, and its clues as plain words."""
    return [url, " ".join([clues.site, *clues.words, *clues.codes[:2]]).strip()]


def name_words(text: str | None) -> set[str]:
    """The words of a name, with plurals and possessives folded: "Levi's Jeans" and "levis-jean" agree."""
    return {word[:-1] if len(word) > 3 and word.endswith("s") and not word.isdigit() else word for word in tokens(text)}


def _stem(code: str) -> str:
    """A code without the letters a shop adds at its end: Converse's M9160MP is M9160C elsewhere."""
    return re.sub(r"[a-z]+$", "", alnum(code))


def code_found(code: str, text: str) -> bool:
    """Does ``text`` show ``code``?

    Separators may differ ("00501-0114" for 005010114), and the code without the letters a shop
    adds at its end counts too, when five or more characters are left: 162050MP is found as
    162050C. Neighbouring letters or digits make it another code, and a digit after the stem
    makes it another number.
    """
    compact = alnum(code)
    if len(compact) < 5:
        return False
    variants = {compact: r"(?![a-z0-9])"}
    stem = _stem(code)
    if stem != compact and len(stem) >= 5:
        variants[stem] = r"(?!\d)"
    folded = fold(text)
    return any(
        re.search(r"(?<![a-z0-9])" + r"[\s\-_/]?".join(map(re.escape, variant)) + ending, folded)
        for variant, ending in variants.items()
    )


def codes_agree(first: str, second: str) -> bool:
    """Do two style codes name the same product? One may extend the other, or they differ only in the shop's letters at the end."""
    a, b = alnum(first), alnum(second)
    if len(a) < 5 or len(b) < 5:
        return False
    return a in b or b in a or (_stem(first) == _stem(second) and len(_stem(first)) >= 5)


def names_agree(title: str, clues: LinkClues) -> bool:
    """Does a product name agree with the name words of the link?

    Nearly every word of the name must be in the link (the shop's name counts, since brand shops
    leave the brand out of their links), and the two must share at least half of the link's words.
    Both directions matter: "Trainers" alone would fit a category link, and a long name with
    words the link does not have is another product.
    """
    title_words = name_words(title)
    link_words = name_words(" ".join(clues.words))
    if not title_words or not link_words:
        return False
    shared = title_words & link_words
    explained = title_words & (link_words | name_words(clues.site))
    return len(shared) >= 2 and len(explained) / len(title_words) >= 0.75 and len(shared) / len(link_words) >= 0.5


def rank_pages(url: str, clues: LinkClues, hits: Iterable[SearchHit]) -> list[Candidate]:
    """The pages most likely to show the product: the pasted page itself, then pages with its code, then by name.

    Pages without enough text, and pages that show neither a code nor half of the link's name
    words, are left out.
    """
    origin = url_key(url)
    link_words = name_words(" ".join(clues.words))
    seen: set[str] = set()
    candidates: list[Candidate] = []
    for hit in hits:
        key = url_key(hit.url)
        text = (hit.raw_content or "")[: limits.IDENTIFY_TEXT_CHARS]
        if key in seen or len(text.strip()) < limits.MIN_PAGE_CHARS:
            continue
        seen.add(key)
        evidence = f"{hit.url}\n{hit.title}\n{text}"
        code_match = any(code_found(code, evidence) for code in clues.codes)
        shown = name_words(f"{hit.title} {text[:2000]}")
        overlap = len(link_words & shown) / len(link_words) if link_words else 0.0
        own_page = key == origin
        if own_page or code_match or overlap >= 0.5:
            candidates.append(Candidate(hit.url, hit.title, text, hit.images, own_page, code_match, overlap))
    candidates.sort(key=lambda c: (c.own_page, c.code_match, c.name_overlap), reverse=True)
    return candidates[: limits.MAX_IDENTIFY_PAGES]


def build_prompt(url: str, clues: LinkClues, candidates: Sequence[Candidate]) -> str:
    named = ", ".join(filter(None, [" ".join(clues.words), *clues.codes])) or "nothing beyond the shop's name"
    pages = "\n\n".join(
        f"PAGE {number}: {candidate.url}\n{candidate.title}\n{candidate.text}" for number, candidate in enumerate(candidates, 1)
    )
    return f"""A shopper pasted this product link, but the shop's page could not be read: {url}
The link itself names: {named}

Below are pages found on the web. Pick the ONE page that shows this exact product (the same model,
and the same colour when the link names one) and fill in the schema from that page alone.
- source: the number of that page, or null when no page shows this product.
- title: the product name as printed on that page, without the shop name.
- brand: the brand as printed.
- category: a short English product type, for example "denim jacket" or "running shoes".
- color: the colour of the shown variant, as printed.
- sku: the style, model or article code printed on that page. Not an order number or barcode.
- price_text: the current price exactly as printed, including the currency sign.
- image_url: the main product image address, only if it appears in that page's text.

{pages}"""


def verify_identification(
    url: str, clues: LinkClues, proposal: ProductIdentification, candidates: Sequence[Candidate]
) -> tuple[ProductCore, Candidate]:
    """Keep the identification only when the picked page proves it, and only the facts that page prints.

    The page proves it when it is the pasted page itself, when its product name agrees with the
    link's name, or when it shows the link's code and the product Gemini read there is the one
    with that code: its own style code agrees with the link's, or its name shares the link's words.
    That last check stops a page that lists the code only under "you may also like". The colour,
    style code and photo are kept only when the exact variant is certain, and a price only from
    the pasted page itself.

    Raises:
        ResolveError: when no page proves the identification.
    """
    if proposal.source is None or not 1 <= proposal.source <= len(candidates):
        raise ResolveError(NOT_FOUND)
    chosen = candidates[proposal.source - 1]
    text = f"{chosen.title}\n{chosen.text}"
    title = clean_value(proposal.title, 160)
    if not title or not is_grounded(title, text, min_overlap=0.6):
        raise ResolveError(NOT_FOUND)

    details = checked_details(url, proposal, text)
    link_words = name_words(" ".join(clues.words))
    shared = name_words(title) & link_words
    sku_agrees = bool(details["sku"]) and any(codes_agree(details["sku"], code) for code in clues.codes)
    by_code = chosen.code_match and (
        sku_agrees or not link_words or len(shared) >= 2 or len(shared) / len(link_words) >= 0.5
    )
    exact = chosen.own_page or by_code
    if not (exact or names_agree(title, clues)):
        raise ResolveError(NOT_FOUND)

    if details["sku"] and not (chosen.own_page or sku_agrees):
        details["sku"] = None  # a code the link does not share may belong to another colour
    if details["color"] and not (exact or name_words(details["color"]) <= link_words):
        details["color"] = None

    price = parse_price(proposal.price_text) if chosen.own_page else None
    verified = price is not None and price_in_text(price, text)
    image = pick_image(proposal.image_url, chosen.images, text) if exact else None
    if exact and image is None:
        # Some shop pages arrive without their pictures. Another page that shows the same code and
        # the link's name shows the same product, so its photo will do.
        for other in candidates:
            if other is not chosen and other.code_match and other.name_overlap >= 0.5:
                image = pick_image(None, other.images, other.text)
                if image:
                    break
    core = ProductCore(
        url=url,
        retailer=hostname(url),
        title=title,
        **details,
        price=float(price.amount) if price and verified else None,
        currency=price.currency if price and verified else None,
        price_verified=verified,
        image_url=image,
        identified_from=None if chosen.own_page else chosen.url,
    )
    return core, chosen


async def identify_product(url: str, clues: LinkClues, search: SearchClient, llm: LLMClient) -> ResolvedProduct:
    """Find the product behind ``url`` from the clues in its link and from pages elsewhere on the web.

    Raises:
        ResolveError: when no page found can be shown to sell the product.
    """
    results = await asyncio.gather(
        *(
            search.search(query, max_results=limits.IDENTIFY_SEARCH_RESULTS, include_raw_content=True)
            for query in search_queries(url, clues)
        )
    )
    candidates = rank_pages(url, clues, [hit for hits in results for hit in hits])
    if not candidates:
        raise ResolveError(NOT_FOUND)
    proposal = await llm.generate(
        task="identify",
        subject=url,
        system=SYSTEM,
        prompt=build_prompt(url, clues, candidates),
        schema=ProductIdentification,
    )
    core, chosen = verify_identification(url, clues, proposal, candidates)
    return ResolvedProduct(core=core, page_text=f"{chosen.title}\n{chosen.text}")
