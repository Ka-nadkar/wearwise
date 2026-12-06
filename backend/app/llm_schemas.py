"""The shapes Gemini is asked to fill in (structured output).

Every field here is a *proposal*. The agents check each one against the page text or the search
results before anything reaches the user. The models deliberately have no default values: the
Gemini API rejects defaults in a response schema, and a required field makes the model state
"null" or "[]" explicitly instead of silently omitting a value.
"""
from __future__ import annotations

from pydantic import BaseModel


class ProductExtraction(BaseModel):
    """Facts about the product on a page."""

    is_product_page: bool
    title: str | None
    brand: str | None
    category: str | None  # a short English product type, such as "denim jacket"
    color: str | None
    sku: str | None  # style, model or article code printed on the page
    price_text: str | None  # the current price exactly as printed, including the currency sign
    image_url: str | None


class ProductIdentification(BaseModel):
    """The product a link points to, read from one of several pages found on the web."""

    source: int | None  # the number of the page that shows this exact product, null when none does
    title: str | None
    brand: str | None
    category: str | None
    color: str | None
    sku: str | None
    price_text: str | None
    image_url: str | None


class OfferProposal(BaseModel):
    """What the AI read from one candidate page from another shop."""

    candidate_id: int
    same_product: bool  # same brand, model and colour; the size does not matter
    price_text: str | None  # current price exactly as printed, or null when none is visible


class OfferProposals(BaseModel):
    offers: list[OfferProposal]


class ReviewPointProposal(BaseModel):
    """A pro or a con, with the verbatim passage and the source it was copied from."""

    text: str  # at most ten words
    quote: str  # copied word for word from the source
    source_id: int


class ReviewExtraction(BaseModel):
    sentiment_score: float  # -1 very negative, 0 mixed, 1 very positive; based only on the sources
    pros: list[ReviewPointProposal]
    cons: list[ReviewPointProposal]
    summary: str  # at most two sentences; last so that it is written after the points it restates


class SpecExtraction(BaseModel):
    """Specifications copied from a product page, in the page's own language."""

    materials: list[str]  # e.g. "98% cotton", "2% elastane"
    sizes: list[str]  # sizes shown as available, e.g. "S", "M", "42"
    care: list[str]  # e.g. "Machine wash at 30 degrees"
    fit: str | None  # e.g. "Slim fit"
    origin: str | None  # e.g. "Made in Portugal"
    features: list[str]  # other notable details: pockets, closure, lining
