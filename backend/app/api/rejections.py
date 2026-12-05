"""Wrong matches: the user says an offer is not the same product, and it never comes back."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_service, get_watchlist
from app.core.urls import normalize_url
from app.repository import Watchlist, snapshot_of
from app.schemas import RejectionOutcome, RejectRequest, RestoreOutcome
from app.service import AnalysisService, without_offers

router = APIRouter(prefix="/api", tags=["rejections"])


@router.post("/rejections")
def reject_offer(
    body: RejectRequest, service: AnalysisService = Depends(get_service), watchlist: Watchlist = Depends(get_watchlist)
) -> RejectionOutcome:
    """Remember that an offer is not the product behind ``url``.

    The offer is left out of every later analysis and refresh of that product. When the product is on
    the watchlist its saved analysis and card are corrected too, so they agree with what the detail
    view shows. The answer carries the prices panel without the offer (from the remembered analysis,
    or the saved one) so the page can update at once; it is ``null`` when the analysis is not known.
    """
    watchlist.reject(body.url, body.offer_url)
    hidden = watchlist.rejected_urls(body.url)

    saved = None
    item = watchlist.get_by_url(body.url)
    if item is not None:
        saved = without_offers(snapshot_of(item), hidden)
        watchlist.correct_latest(item, saved)

    known = service.cached(body.url)
    if known is None:
        known = saved
    prices = without_offers(known, hidden).prices if known is not None else None
    return RejectionOutcome(rejected=len(hidden), prices=prices)


@router.delete("/rejections")
def restore_offers(
    url: str, service: AnalysisService = Depends(get_service), watchlist: Watchlist = Depends(get_watchlist)
) -> RestoreOutcome:
    """Show every rejected offer of the product behind ``url`` again, from the next analysis on."""
    try:
        origin = normalize_url(url)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    service.forget(origin)  # a remembered answer was made without those offers
    return RestoreOutcome(restored=watchlist.restore(origin))
