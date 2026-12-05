"""Offer matching: does a page from another shop sell the *same* product?

Gemini proposes candidate pages and a yes/no hint for each. This module turns the hint, together
with facts that can be checked in the page text, into a confidence score between 0 and 1.
The AI can never lift an offer over a threshold on its own: its hint weighs only 10 %.
Every reason shown to the user is produced here, from checked facts, never taken from AI prose.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.core.pricing import Money
from app.core.text import alnum, tokens

CONFIRMED_THRESHOLD = 0.70
POSSIBLE_THRESHOLD = 0.50
MIN_SKU_LENGTH = 5  # shorter codes ("501") appear by chance in too many pages

# How much each piece of evidence counts. Evidence that cannot be checked (for example the
# colour of a product whose colour is unknown) is left out and the other weights are rescaled.
WEIGHTS = {"title": 0.30, "brand": 0.20, "sku": 0.20, "color": 0.10, "price": 0.10, "llm": 0.10}

COLOR_WORDS = frozenset(
    "black white blue navy red green grey gray beige brown pink yellow orange purple cream "
    "khaki olive burgundy tan ivory silver gold".split()
)

Level = Literal["confirmed", "possible", "rejected"]


@dataclass(frozen=True)
class OriginFacts:
    """What we know about the product the user pasted."""

    title: str
    brand: str | None
    color: str | None
    sku: str | None
    price: Money | None


@dataclass(frozen=True)
class CandidateFacts:
    """A page from another shop that might sell the same product."""

    url: str
    title: str
    text: str  # page text (or search snippet) the facts are checked against
    price: Money  # already verified to appear in ``text``
    llm_same_product: bool  # Gemini's hint


@dataclass(frozen=True)
class MatchResult:
    score: float
    level: Level
    reasons: tuple[str, ...]
    components: dict[str, float | None]


def _price_plausibility(origin: Money | None, offer: Money) -> float | None:
    """1.0 inside 0.5x to 1.6x of the original price, fading to 0 towards 0.2x and 3x."""
    if origin is None or origin.currency != offer.currency or origin.amount <= 0:
        return None
    ratio = float(offer.amount / origin.amount)
    if 0.5 <= ratio <= 1.6:
        return 1.0
    if ratio < 0.5:
        return max(0.0, (ratio - 0.2) / 0.3)
    return max(0.0, (3.0 - ratio) / 1.4)


def score_candidate(origin: OriginFacts, candidate: CandidateFacts) -> MatchResult:
    """Score how likely ``candidate`` is the same product as ``origin``."""
    head = candidate.text[:1500]
    title_tokens = tokens(candidate.title)
    evidence_tokens = tokens(f"{candidate.title} {candidate.url} {head}")
    components: dict[str, float | None] = {}

    # Title: how many of the original's name words the candidate shows (recall, 70 %) and how
    # similar the two titles are overall (Jaccard, 30 %).
    origin_tokens = tokens(origin.title)
    if origin_tokens:
        covered = origin_tokens & (title_tokens | tokens(candidate.text[:600]))
        union = origin_tokens | title_tokens
        jaccard = len(origin_tokens & title_tokens) / len(union) if union else 0.0
        components["title"] = 0.7 * len(covered) / len(origin_tokens) + 0.3 * jaccard
    else:
        components["title"] = None

    brand_tokens = tokens(origin.brand)
    components["brand"] = (1.0 if brand_tokens <= evidence_tokens else 0.0) if brand_tokens else None

    color_tokens = tokens(origin.color)
    if not color_tokens:
        components["color"] = None
    elif color_tokens & evidence_tokens:
        components["color"] = 1.0
    elif COLOR_WORDS & evidence_tokens:
        components["color"] = 0.0  # the page names other colours but not ours
    else:
        components["color"] = 0.5  # the page does not say

    sku = alnum(origin.sku)
    if len(sku) >= MIN_SKU_LENGTH:
        haystack = alnum(f"{candidate.url} {candidate.title} {candidate.text}")
        components["sku"] = 1.0 if sku in haystack else 0.0
    else:
        components["sku"] = None

    components["price"] = _price_plausibility(origin.price, candidate.price)
    components["llm"] = 1.0 if candidate.llm_same_product else 0.0

    used = {name: value for name, value in components.items() if value is not None}
    score = sum(WEIGHTS[name] * value for name, value in used.items()) / sum(WEIGHTS[name] for name in used)

    if components["sku"] == 1.0:
        score = max(score, 0.85)  # a shared style code is the strongest evidence there is
    elif not candidate.llm_same_product:
        score = min(score, POSSIBLE_THRESHOLD - 0.01)  # the AI doubts it and nothing else proves it

    level: Level = (
        "confirmed" if score >= CONFIRMED_THRESHOLD else "possible" if score >= POSSIBLE_THRESHOLD else "rejected"
    )
    return MatchResult(score=round(score, 3), level=level, reasons=_reasons(origin, components), components=components)


def _reasons(origin: OriginFacts, components: dict[str, float | None]) -> tuple[str, ...]:
    """Human-readable evidence, built only from checked facts."""
    reasons: list[str] = []
    if components["sku"] == 1.0:
        reasons.append(f"Same style code ({origin.sku})")
    if components["brand"] == 1.0:
        reasons.append(f"Brand matches ({origin.brand})")
    elif components["brand"] == 0.0:
        reasons.append("Brand not found on the page")
    title = components["title"]
    if title is not None and title >= 0.6:
        reasons.append(f"Product name overlaps {round(title * 100)}%")
    if components["color"] == 1.0:
        reasons.append(f"Colour matches ({origin.color})")
    elif components["color"] == 0.0:
        reasons.append("A different colour is mentioned")
    price = components["price"]
    if price == 1.0:
        reasons.append("Price is in the expected range")
    elif price is not None and price < 0.5:
        reasons.append("Price is far from the original: check carefully")
    return tuple(reasons[:5])
