"""Orchestrator: runs the agents for one link and reports each result the moment it is ready.

The resolver goes first because everything else needs to know what the product is. When the shop's
page cannot be used, the identifier finds the product from its link and from pages elsewhere. Prices,
reviews and specs are independent of each other, so they run in parallel and are streamed in the
order they finish. A failing agent costs only its own panel: the other two still arrive.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Collection
from datetime import datetime, timezone

from app.agents.identifier import identify_product, searchable
from app.agents.prices import run_prices
from app.agents.resolver import PageUnreadable, ResolveError, resolve_product
from app.agents.reviews import run_reviews
from app.agents.specs import run_specs
from app.clients.base import ExternalServiceError, LLMClient, RateLimited, SearchClient
from app.core.urls import link_clues
from app.events import (
    DoneEvent,
    Event,
    FatalEvent,
    MetaEvent,
    PanelEvent,
    PricesEvent,
    ProductEvent,
    ReviewsEvent,
    SpecsEvent,
    StageEvent,
)
from app.schemas import PricesPanel, ReviewsPanel, SpecsPanel

logger = logging.getLogger(__name__)

BUSY = "The search or AI service is busy right now. Wait a minute and try again."
FAILED = "Something went wrong while analysing this product. Please try again."

_PANELS = {
    "prices": (PricesPanel, PricesEvent),
    "reviews": (ReviewsPanel, ReviewsEvent),
    "specs": (SpecsPanel, SpecsEvent),
}


def friendly(error: Exception) -> str:
    """A sentence the user can read. Only messages written for users are passed on."""
    if isinstance(error, RateLimited):
        return BUSY
    if isinstance(error, ExternalServiceError):
        return error.message
    return FAILED


async def _guarded(name: str, work: Awaitable) -> PanelEvent:
    """Await one agent and turn any failure into an error panel instead of an exception."""
    panel_class, event_class = _PANELS[name]
    try:
        panel = await work
    except Exception as error:
        if not isinstance(error, ExternalServiceError):
            logger.exception("The %s agent failed", name)
        panel = panel_class(status="error", message=friendly(error))
    return event_class(panel=panel)


async def analyze(
    url: str, *, search: SearchClient, llm: LLMClient, mode: str, exclude_urls: Collection[str] = ()
) -> AsyncIterator[Event]:
    """Analyse one product link, yielding events as results become available.

    ``url`` must already be normalised. ``exclude_urls`` are offers the user rejected as wrong matches.
    """
    yield MetaEvent(url=url, mode=mode)
    try:
        try:
            resolved = await resolve_product(url, search, llm)
        except ResolveError as problem:
            clues = link_clues(url)
            if not searchable(clues, page_was_read=not isinstance(problem, PageUnreadable)):
                raise
            yield StageEvent(stage="identifying")
            resolved = await identify_product(url, clues, search, llm)
    except ResolveError as error:
        yield FatalEvent(message=error.message)
        return
    except Exception as error:
        if not isinstance(error, ExternalServiceError):
            logger.exception("Could not resolve %s", url)
        yield FatalEvent(message=friendly(error))
        return

    core = resolved.core
    yield ProductEvent(product=core)

    # Reviews printed on another shop's page must not be credited to the pasted shop.
    shop_page_text = "" if core.identified_from else resolved.page_text
    work = {
        "prices": run_prices(core, search, llm, exclude_urls=exclude_urls),
        "reviews": run_reviews(core, shop_page_text, search, llm),
        "specs": run_specs(core, resolved.page_text, llm),
    }
    tasks = [asyncio.create_task(_guarded(name, coroutine)) for name, coroutine in work.items()]
    try:
        for finished in asyncio.as_completed(tasks):
            yield await finished
    finally:
        for task in tasks:
            task.cancel()  # a no-op for finished tasks; stops the rest when the browser went away
    yield DoneEvent(analyzed_at=datetime.now(timezone.utc), mode=mode)
