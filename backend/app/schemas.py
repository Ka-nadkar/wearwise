"""Data shapes of the public API: what the browser receives from the back-end.

The shapes Gemini is asked to produce live in ``llm_schemas.py``. They are kept apart on purpose:
an AI proposal is never sent to the browser as it is, only the verified result built from it.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.urls import normalize_url

Status = Literal["ok", "insufficient_data", "error"]
OfferLevel = Literal["confirmed", "possible"]
Sentiment = Literal["positive", "mixed", "negative"]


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


class AnalysisResult(BaseModel):
    """Everything learned about one link. Cached briefly, and saved to the watchlist on request."""

    product: ProductCore
    prices: PricesPanel
    reviews: ReviewsPanel
    specs: SpecsPanel
    analyzed_at: datetime
    mode: str
