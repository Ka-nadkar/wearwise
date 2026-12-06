"""The messages streamed to the browser while a link is analysed.

They travel as NDJSON, one JSON object per line. The browser draws each panel the moment its event
arrives, so a slow panel never holds back a fast one. Every event has a ``type`` the browser can
switch on: ``meta``, ``stage``, ``product``, ``prices``, ``reviews``, ``specs``, ``fatal`` or ``done``.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas import AnalysisResult, PricesPanel, ProductCore, ReviewsPanel, SpecsPanel


class _Event(BaseModel):
    def to_line(self) -> str:
        """The event as one line of NDJSON."""
        return self.model_dump_json() + "\n"


class MetaEvent(_Event):
    """First event: which link is analysed, in which mode, and whether the answer comes from the cache."""

    type: Literal["meta"] = "meta"
    url: str
    mode: str
    cached: bool = False


class StageEvent(_Event):
    """A longer road was taken: the shop's page could not be used, so the product is being
    identified from its link and from pages elsewhere on the web."""

    type: Literal["stage"] = "stage"
    stage: Literal["identifying"]


class ProductEvent(_Event):
    """The product behind the link was identified. The three panels follow."""

    type: Literal["product"] = "product"
    product: ProductCore


class PricesEvent(_Event):
    type: Literal["prices"] = "prices"
    panel: PricesPanel


class ReviewsEvent(_Event):
    type: Literal["reviews"] = "reviews"
    panel: ReviewsPanel


class SpecsEvent(_Event):
    type: Literal["specs"] = "specs"
    panel: SpecsPanel


class FatalEvent(_Event):
    """The link could not be analysed at all. The message is safe to show to the user."""

    type: Literal["fatal"] = "fatal"
    message: str


class DoneEvent(_Event):
    """Last event of a successful stream: every panel has been sent."""

    type: Literal["done"] = "done"
    analyzed_at: datetime
    mode: str


PanelEvent = PricesEvent | ReviewsEvent | SpecsEvent
Event = MetaEvent | StageEvent | ProductEvent | PricesEvent | ReviewsEvent | SpecsEvent | FatalEvent | DoneEvent


def events_for(result: AnalysisResult, *, cached: bool = False) -> list[Event]:
    """The whole event sequence of a finished analysis, used to replay a cached one."""
    return [
        MetaEvent(url=result.product.url, mode=result.mode, cached=cached),
        ProductEvent(product=result.product),
        PricesEvent(panel=result.prices),
        ReviewsEvent(panel=result.reviews),
        SpecsEvent(panel=result.specs),
        DoneEvent(analyzed_at=result.analyzed_at, mode=result.mode),
    ]
