"""Prices agent: find the same product in other shops and verify every price.

Tavily finds candidate pages and reads them. Gemini reads each page once and proposes whether it
sells the same product and what it costs. Plain code then decides what is believed:

* a price counts only when the amount also appears in the page text;
* a match counts only when the confidence score from ``core.matching`` is high enough.
"""
from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app import limits
from app.agents.common import product_name, system_prompt
from app.clients.base import ExternalServiceError, ExtractedPage, LLMClient, SearchClient, SearchHit
from app.core.matching import CandidateFacts, OriginFacts, score_candidate
from app.core.pricing import Money, parse_price, price_in_text
from app.core.urls import hostname, registered_domain, url_key
from app.llm_schemas import OfferProposal, OfferProposals
from app.schemas import Offer, PricesPanel, ProductCore

SYSTEM = system_prompt(
    "You compare product pages from different online shops. Use only the text you are given. "
    "Never guess a price: copy it exactly as printed, or answer null. Be strict about what counts "
    "as the same product: same brand, same model and same colour."
)

# Sites whose price says nothing about what a shop charges for the product new. Matched on the
# name part of the domain, so ebay.de and ebay.co.uk count as well as ebay.com.
NON_SHOP_NAMES = frozenset(
    {
        # they talk about products
        "reddit", "youtube", "pinterest", "facebook", "instagram", "tiktok", "x", "twitter", "quora",
        "wikipedia", "medium", "trustpilot",
        # resale and classified ads: one seller's used or auction price
        "ebay", "etsy", "poshmark", "depop", "vinted", "mercari", "grailed", "stockx", "goat",
        "kleinanzeigen", "picclick", "olx", "marktplaats",
        # they compare many shops, so the price shown is somebody else's "from" price
        "idealo", "pricerunner", "pricespy", "prisjakt", "geizhals", "skinflint", "bestprice", "skroutz",
        "kelkoo", "shopzilla", "twenga", "klarna", "google", "lyst", "stylight", "shopstyle", "sneakerjagers",
    }
)


def is_shop(domain: str) -> bool:
    """True for a registered domain that may sell the product itself."""
    return bool(domain) and domain.split(".")[0] not in NON_SHOP_NAMES


@dataclass(frozen=True)
class Candidate:
    """A page from another shop, with the text Gemini was shown and every price is checked against."""

    id: int
    url: str
    title: str
    text: str


def search_queries(core: ProductCore) -> list[str]:
    """The searches to run. The style code query comes first: it is the most precise one."""
    name = product_name(core)
    queries = []
    if core.sku:
        queries.append(" ".join(part for part in (core.brand, core.sku, core.category) if part)[:100])
    queries.append(f"{name[:90]} buy online")
    return queries


def pick_candidates(
    hits: Iterable[SearchHit], *, origin_url: str, exclude_urls: Iterable[str] = (), limit: int = limits.MAX_CANDIDATES
) -> list[SearchHit]:
    """Choose the pages worth reading: other shops only, one page per shop, no links the user rejected."""
    origin_domain = registered_domain(hostname(origin_url))
    excluded = {url_key(url) for url in exclude_urls} | {url_key(origin_url)}
    seen_urls: set[str] = set()
    seen_domains: set[str] = set()
    chosen: list[SearchHit] = []
    for hit in hits:
        domain = registered_domain(hostname(hit.url))
        if url_key(hit.url) in excluded | seen_urls or domain in seen_domains:
            continue
        if domain == origin_domain or not is_shop(domain):
            continue
        seen_urls.add(url_key(hit.url))
        seen_domains.add(domain)
        chosen.append(hit)
        if len(chosen) == limit:
            break
    return chosen


def _candidate_text(hit: SearchHit, page: ExtractedPage | None) -> str:
    text = page.text if page else (hit.raw_content or hit.content)
    return text[: limits.CANDIDATE_TEXT_CHARS]


def build_prompt(core: ProductCore, candidates: Sequence[Candidate]) -> str:
    facts = [f"Title: {core.title}"]
    for label, value in (("Brand", core.brand), ("Colour", core.color), ("Style code", core.sku)):
        if value:
            facts.append(f"{label}: {value}")
    if core.price is not None and core.currency:
        facts.append(f"Price: {core.price:.2f} {core.currency}")
    blocks = "\n\n".join(
        f"--- CANDIDATE {c.id} ---\nURL: {c.url}\nTitle: {c.title}\n{c.text}" for c in candidates
    )
    return f"""The original product:
{chr(10).join(facts)}

Below are {len(candidates)} pages from other shops. Return one entry for EACH candidate:
- candidate_id: the number of the candidate.
- same_product: true only if the page sells the same brand and model in the same colour. The size does not matter. Answer false for another model, another colour, or a page that is not a product page.
- price_text: the current price of this product exactly as printed in the candidate text, including the currency sign. Ignore crossed-out prices. Answer null if no price is visible.

{blocks}"""


def _origin_facts(core: ProductCore) -> OriginFacts:
    price = Money(Decimal(str(core.price)), core.currency) if core.price is not None and core.currency else None
    return OriginFacts(title=core.title, brand=core.brand, color=core.color, sku=core.sku, price=price)


def verify_offers(core: ProductCore, candidates: Sequence[Candidate], proposals: Iterable[OfferProposal]) -> list[Offer]:
    """Turn Gemini's proposals into offers, dropping every one that cannot be verified."""
    origin = _origin_facts(core)
    by_id = {candidate.id: candidate for candidate in candidates}
    seen: set[int] = set()
    offers: list[Offer] = []
    for proposal in proposals:
        candidate = by_id.get(proposal.candidate_id)
        if candidate is None or proposal.candidate_id in seen:
            continue
        seen.add(proposal.candidate_id)
        price = parse_price(proposal.price_text)
        if price is None or not price_in_text(price, candidate.text):
            continue  # an unverifiable price never reaches the user
        match = score_candidate(
            origin,
            CandidateFacts(
                url=candidate.url,
                title=candidate.title,
                text=candidate.text,
                price=price,
                llm_same_product=proposal.same_product,
            ),
        )
        if match.level == "rejected":
            continue
        offers.append(
            Offer(
                url=candidate.url,
                retailer=hostname(candidate.url),
                title=candidate.title[:160],
                price=float(price.amount),
                currency=price.currency,
                confidence=match.score,
                level=match.level,
                reasons=list(match.reasons),
            )
        )
    offers.sort(key=lambda offer: (offer.level != "confirmed", offer.price))
    return offers


def summarise(core: ProductCore, offers: list[Offer]) -> PricesPanel:
    """Build the panel: the cheapest confirmed offer in the product's currency is the best price."""
    if not offers:
        return PricesPanel(
            status="insufficient_data",
            message="No other shop showed this product with a price I could verify.",
            origin_price=core.price,
            currency=core.currency,
        )
    confirmed = [offer for offer in offers if offer.level == "confirmed"]
    currency = core.currency or (Counter(o.currency for o in confirmed).most_common(1)[0][0] if confirmed else None)
    comparable = [offer for offer in confirmed if offer.currency == currency]
    best = min(comparable, key=lambda offer: offer.price) if comparable else None
    savings = None
    if best and core.price is not None and core.currency == best.currency and best.price < core.price:
        savings = round(core.price - best.price, 2)
    return PricesPanel(
        status="ok",
        origin_price=core.price,
        currency=currency,
        offers=offers,
        best_offer_url=best.url if best else None,
        savings=savings,
    )


async def run_prices(
    core: ProductCore, search: SearchClient, llm: LLMClient, *, exclude_urls: Iterable[str] = ()
) -> PricesPanel:
    """Find, read and verify offers from other shops. Links in ``exclude_urls`` (rejected matches) are skipped."""
    result_lists = await asyncio.gather(*(search.search(query, max_results=6) for query in search_queries(core)))
    hits = [hit for found in result_lists for hit in found]
    chosen = pick_candidates(hits, origin_url=core.url, exclude_urls=exclude_urls)
    try:
        pages = await search.extract([hit.url for hit in chosen]) if chosen else {}
    except ExternalServiceError:
        pages = {}  # the search snippets are all we have, and they rarely show prices
    candidates = [
        Candidate(id=position, url=hit.url, title=hit.title, text=_candidate_text(hit, pages.get(hit.url)))
        for position, hit in enumerate(chosen, start=1)
    ]
    candidates = [candidate for candidate in candidates if candidate.text.strip()]
    if not candidates:
        return summarise(core, [])
    answer = await llm.generate(
        task="prices", subject=core.url, system=SYSTEM, prompt=build_prompt(core, candidates), schema=OfferProposals
    )
    return summarise(core, verify_offers(core, candidates, answer.offers))
