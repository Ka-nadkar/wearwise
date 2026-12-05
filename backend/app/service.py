"""Analysis service: the single entry point the API uses to analyse a link.

It wraps the orchestrator in a short-lived in-memory cache. Looking at the same product twice, or
saving it to the watchlist right after looking at it, then costs no further calls to Tavily or
Gemini. Only complete analyses are remembered: a panel that failed is worth retrying, not keeping.
"""
from __future__ import annotations

import time
from collections.abc import AsyncIterator, Callable, Collection

from app import orchestrator
from app.agents.prices import run_prices, summarise
from app.agents.resolver import resolve_product
from app.clients.base import LLMClient, SearchClient
from app.core.urls import url_key
from app.events import DoneEvent, Event, PricesEvent, ProductEvent, ReviewsEvent, SpecsEvent, events_for
from app.schemas import AnalysisResult, PricesPanel, ProductCore, ReviewsPanel, SpecsPanel

MAX_CACHED = 100


def without_offers(result: AnalysisResult, rejected: Collection[str]) -> AnalysisResult:
    """The result minus the offers the user rejected as wrong matches, with the best price worked out again."""
    if not rejected:
        return result
    drop = {url_key(url) for url in rejected}
    kept = [offer for offer in result.prices.offers if url_key(offer.url) not in drop]
    if len(kept) == len(result.prices.offers):
        return result
    return result.model_copy(update={"prices": summarise(result.product, kept)})


class AnalysisService:
    """Analyses links and remembers complete results for ``ttl_seconds``.

    Links passed in must already be normalised: that is how the cache recognises the same product.
    """

    def __init__(
        self,
        search: SearchClient,
        llm: LLMClient,
        *,
        mode: str,
        ttl_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        max_entries: int = MAX_CACHED,
    ) -> None:
        self._search = search
        self._llm = llm
        self.mode = mode
        self._ttl = ttl_seconds
        self._clock = clock
        self._max_entries = max_entries
        self._cache: dict[str, tuple[float, AnalysisResult]] = {}  # url -> (expires at, result), oldest first

    def cached(self, url: str) -> AnalysisResult | None:
        """The remembered result for ``url``, if it is still fresh. The watchlist saves products from here."""
        entry = self._cache.get(url)
        if entry is None:
            return None
        expires_at, result = entry
        if self._clock() >= expires_at:
            del self._cache[url]
            return None
        return result

    async def refresh(self, url: str, *, exclude_urls: Collection[str] = ()) -> tuple[ProductCore, PricesPanel]:
        """Look at one product's price again: read its page and compare the shops, nothing else.

        Reviews and specs do not change from one day to the next, so they are not run again. What
        was remembered for ``url`` is older than this answer, so it is dropped.

        Raises:
            ResolveError: the link no longer works as a product page.
            ExternalServiceError: a service failed. The message is safe to show.
        """
        resolved = await resolve_product(url, self._search, self._llm)
        prices = await run_prices(resolved.core, self._search, self._llm, exclude_urls=exclude_urls)
        self.forget(url)
        return resolved.core, prices

    def forget(self, url: str) -> None:
        """Drop the remembered answer for ``url``, so the next look analyses it again."""
        self._cache.pop(url, None)

    def _store(self, url: str, result: AnalysisResult) -> None:
        if self._ttl <= 0:
            return
        self._cache.pop(url, None)  # re-insert so that dict order stays oldest first
        self._cache[url] = (self._clock() + self._ttl, result)
        while len(self._cache) > self._max_entries:
            del self._cache[next(iter(self._cache))]

    async def analyze(
        self, url: str, *, fresh: bool = False, exclude_urls: Collection[str] = ()
    ) -> AsyncIterator[Event]:
        """Stream the analysis of ``url``: from the cache when possible, otherwise by running the agents.

        ``fresh`` skips the cache. ``exclude_urls`` are offers the user rejected; they are left out
        of a cached result as well as of a new analysis.
        """
        if not fresh:
            remembered = self.cached(url)
            if remembered is not None:
                for event in events_for(without_offers(remembered, exclude_urls), cached=True):
                    yield event
                return

        product: ProductCore | None = None
        panels: dict[str, PricesPanel | ReviewsPanel | SpecsPanel] = {}
        done: DoneEvent | None = None
        stream = orchestrator.analyze(
            url, search=self._search, llm=self._llm, mode=self.mode, exclude_urls=exclude_urls
        )
        async for event in stream:
            if isinstance(event, ProductEvent):
                product = event.product
            elif isinstance(event, (PricesEvent, ReviewsEvent, SpecsEvent)):
                panels[event.type] = event.panel
            elif isinstance(event, DoneEvent):
                done = event
            yield event

        complete = product is not None and done is not None and len(panels) == 3
        if complete and all(panel.status != "error" for panel in panels.values()):
            self._store(
                url,
                AnalysisResult(
                    product=product,
                    prices=panels["prices"],
                    reviews=panels["reviews"],
                    specs=panels["specs"],
                    analyzed_at=done.analyzed_at,
                    mode=self.mode,
                ),
            )
