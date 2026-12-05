"""The watchlist: save a product, follow its price over time, check its price again."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response

from app.agents.resolver import ResolveError
from app.api.deps import get_service, get_watchlist
from app.clients.base import ExternalServiceError, RateLimited
from app.db import WatchItem
from app.orchestrator import friendly
from app.repository import Watchlist, snapshot_of, summary_of
from app.schemas import SaveRequest, WatchItemDetail, WatchItemSummary
from app.service import AnalysisService, without_offers

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])

EXPIRED = "That analysis has expired. Analyse the link again, then save it."
NOT_FOUND = "That product is not on your watchlist."


def _find(watchlist: Watchlist, item_id: int) -> WatchItem:
    item = watchlist.get(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return item


def _detail(item: WatchItem, watchlist: Watchlist) -> WatchItemDetail:
    """The product with its saved analysis, minus the offers the user rejected since."""
    analysis = without_offers(snapshot_of(item), watchlist.rejected_urls(item.url))
    return WatchItemDetail(**summary_of(item).model_dump(), analysis=analysis)


@router.get("")
def list_products(watchlist: Watchlist = Depends(get_watchlist)) -> list[WatchItemSummary]:
    """Every saved product, the most recently saved first, each with its price history."""
    return [summary_of(item) for item in watchlist.items()]


@router.post("", status_code=201, responses={200: {"description": "The product was already saved; this counts as a new check."}, 409: {"description": EXPIRED}})
def save_product(
    body: SaveRequest,
    response: Response,
    service: AnalysisService = Depends(get_service),
    watchlist: Watchlist = Depends(get_watchlist),
) -> WatchItemSummary:
    """Save the product of an analysis that was just done.

    The analysis is taken from the short-lived cache, so the page sends only the link and the saved
    data is exactly what the user was looking at. Once the cache has expired the answer is 409.
    """
    result = service.cached(body.url)
    if result is None:
        raise HTTPException(status_code=409, detail=EXPIRED)
    item, created = watchlist.save(without_offers(result, watchlist.rejected_urls(body.url)))
    response.status_code = 201 if created else 200
    return summary_of(item)


@router.get("/{item_id}", responses={404: {"description": NOT_FOUND}})
def get_product(item_id: int, watchlist: Watchlist = Depends(get_watchlist)) -> WatchItemDetail:
    """One saved product with its last full analysis and its price history."""
    return _detail(_find(watchlist, item_id), watchlist)


@router.post("/{item_id}/refresh", responses={404: {"description": NOT_FOUND}, 422: {"description": "The link no longer works as a product page."}, 429: {"description": "A service is busy."}, 502: {"description": "A service failed."}})
async def refresh_product(
    item_id: int, service: AnalysisService = Depends(get_service), watchlist: Watchlist = Depends(get_watchlist)
) -> WatchItemDetail:
    """Check the price again: read the product page and the other shops, and add a point to the history.

    Reviews and specs are kept as they were saved.
    """
    item = _find(watchlist, item_id)
    try:
        product, prices = await service.refresh(item.url, exclude_urls=watchlist.rejected_urls(item.url))
    except ResolveError as error:
        raise HTTPException(status_code=422, detail=error.message) from None
    except RateLimited as error:
        raise HTTPException(status_code=429, detail=friendly(error)) from None
    except ExternalServiceError as error:
        raise HTTPException(status_code=502, detail=friendly(error)) from None
    saved = snapshot_of(item)
    watchlist.record(item, saved.model_copy(update={"product": product, "prices": prices, "analyzed_at": datetime.now(timezone.utc)}))
    return _detail(item, watchlist)


@router.delete("/{item_id}", status_code=204, responses={404: {"description": NOT_FOUND}})
def remove_product(item_id: int, watchlist: Watchlist = Depends(get_watchlist)) -> Response:
    """Take a product off the watchlist together with its price history."""
    watchlist.delete(_find(watchlist, item_id))
    return Response(status_code=204)
