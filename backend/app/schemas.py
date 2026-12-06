"""Data shapes of the public API: what the browser receives from the back-end.

The shapes Gemini is asked to produce live in ``llm_schemas.py``. They are kept apart on purpose:
an AI proposal is never sent to the browser as it is, only the verified result built from it.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.urls import normalize_url, url_key

Status = Literal["ok", "insufficient_data", "error"]
OfferLevel = Literal["confirmed", "possible"]
Sentiment = Literal["positive", "mixed", "negative"]


class SampleLink(BaseModel):
    """A product link offered as a one-click example, with the facts its tile on the home page shows.

    The facts are optional: an example whose recording cannot be verified is still a working link.
    """

    slug: str
    label: str
    url: str
    brand: str | None = None
    title: str | None = None
    retailer: str | None = None
    price: float | None = None
    currency: str | None = None
    image_url: str | None = None


class ConfigResponse(BaseModel):
    """Body of ``GET /api/config``: what the browser needs to know before the first analysis."""

    mode: Literal["live", "demo"]
    cache_ttl_seconds: int
    samples: list[SampleLink] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    """Body of ``POST /api/analyze``."""

    url: str
    fresh: bool = False  # skip the short-lived cache and analyse again

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        return normalize_url(value)  # raises ValueError with a message that is safe to show


class ProductCore(BaseModel):
    """The verified facts about the product the user pasted."""

    url: str
    retailer: str
    title: str
    brand: str | None = None
    category: str | None = None
    color: str | None = None
    sku: str | None = None
    price: float | None = None
    currency: str | None = None
    price_verified: bool = False  # True when the price was also found in the page text
    image_url: str | None = None
    # The page the facts were read from when the shop's own page could not be read: the same
    # product at another shop. The shop's own price is then unknown.
    identified_from: str | None = None


class Offer(BaseModel):
    """The same product offered by another shop, with the evidence for the match."""

    url: str
    retailer: str
    title: str
    price: float
    currency: str
    confidence: float  # 0 to 1, computed by code
    level: OfferLevel
    reasons: list[str] = Field(default_factory=list)  # built from checked facts, never from AI prose


class PricesPanel(BaseModel):
    status: Status
    message: str | None = None
    origin_price: float | None = None
    currency: str | None = None
    offers: list[Offer] = Field(default_factory=list)
    best_offer_url: str | None = None  # cheapest confirmed offer in the product's currency
    savings: float | None = None  # origin price minus the best offer, only when positive


class ReviewSource(BaseModel):
    title: str
    url: str


class ReviewPoint(BaseModel):
    """One pro or con, shown together with the verbatim passage that backs it up."""

    text: str
    quote: str
    source_url: str


class ReviewsPanel(BaseModel):
    status: Status
    message: str | None = None
    label: Sentiment | None = None
    score: float | None = None  # -1 (negative) to 1 (positive)
    summary: str | None = None
    pros: list[ReviewPoint] = Field(default_factory=list)
    cons: list[ReviewPoint] = Field(default_factory=list)
    sources: list[ReviewSource] = Field(default_factory=list)


class SpecsPanel(BaseModel):
    status: Status
    message: str | None = None
    materials: list[str] = Field(default_factory=list)
    sizes: list[str] = Field(default_factory=list)
    care: list[str] = Field(default_factory=list)
    fit: str | None = None
    origin: str | None = None
    features: list[str] = Field(default_factory=list)
    source_url: str | None = None  # the page the details were read from, when it is not the shop's own page


class AnalysisResult(BaseModel):
    """Everything learned about one link. Cached briefly, and saved to the watchlist on request."""

    product: ProductCore
    prices: PricesPanel
    reviews: ReviewsPanel
    specs: SpecsPanel
    analyzed_at: datetime
    mode: str


class HistoryPoint(BaseModel):
    """The prices seen at one check of a watchlist product."""

    at: datetime
    origin: float | None = None  # price at the shop whose link was pasted
    best: float | None = None  # cheapest confirmed offer elsewhere


class WatchItemSummary(BaseModel):
    """A product on the watchlist, as shown on its card."""

    id: int
    url: str
    title: str
    brand: str | None = None
    retailer: str
    image_url: str | None = None
    currency: str | None = None
    origin_price: float | None = None  # the last known price at the pasted shop
    best_price: float | None = None  # the last known best price elsewhere
    best_retailer: str | None = None
    saved_at: datetime
    checked_at: datetime
    history: list[HistoryPoint] = Field(default_factory=list)  # oldest first


class WatchItemDetail(WatchItemSummary):
    """A watchlist product with the full analysis saved when it was last checked."""

    analysis: AnalysisResult


class RejectionOutcome(BaseModel):
    """Answer to ``POST /api/rejections``."""

    rejected: int  # how many offers are now hidden for this product
    prices: PricesPanel | None = None  # the prices without them, when the analysis is still known


class RestoreOutcome(BaseModel):
    """Answer to ``DELETE /api/rejections``."""

    restored: int


class SaveRequest(BaseModel):
    """Body of ``POST /api/watchlist``: the link of an analysis that was just done."""

    url: str

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        return normalize_url(value)


class RejectRequest(BaseModel):
    """Body of ``POST /api/rejections``: this offer is not the product behind that link."""

    url: str  # the product the user pasted
    offer_url: str  # the offer that does not match

    @field_validator("url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        return normalize_url(value)

    @field_validator("offer_url")
    @classmethod
    def _check_offer_url(cls, value: str) -> str:
        return url_key(value)  # a search engine's link: compared like the others, never refused
