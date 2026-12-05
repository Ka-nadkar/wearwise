"""Storage for the watchlist: saved analyses, price checks and rejected offers.

Times are stored as naive UTC, because SQLite keeps no time zone, and handed out as aware UTC.
Prices are stored in cents (see ``db.py``) and handed out as plain numbers.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.pricing import Money
from app.core.urls import url_key
from app.db import PricePoint, RejectedMatch, WatchItem
from app.schemas import AnalysisResult, HistoryPoint, WatchItemSummary

HISTORY_LIMIT = 60  # price checks sent to the browser per product


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _naive(moment: datetime) -> datetime:
    return moment.astimezone(timezone.utc).replace(tzinfo=None)


def _aware(moment: datetime) -> datetime:
    return moment.replace(tzinfo=timezone.utc)


def to_minor(price: float, currency: str | None) -> int:
    """A price in cents, rounded half up. Going through ``str`` keeps 0.1 + 0.2 from becoming 30.000000000000004."""
    return Money(Decimal(str(price)), currency or "").minor


def from_minor(minor: int | None) -> float | None:
    return None if minor is None else minor / 100


def _price_point(result: AnalysisResult, when: datetime) -> PricePoint:
    """The prices of one analysis as a history row.

    Every check leaves a row, even one without a verified price: the gap is part of the truth, and
    the card must never show an older check than the one that was just made.
    """
    product, prices = result.product, result.prices
    best = next((offer for offer in prices.offers if offer.url == prices.best_offer_url), None)
    origin_minor = to_minor(product.price, product.currency) if product.price is not None else None
    return PricePoint(
        observed_at=_naive(when),
        currency=product.currency if origin_minor is not None else (best.currency if best else None),
        origin_minor=origin_minor,
        best_minor=to_minor(best.price, best.currency) if best else None,
        best_retailer=best.retailer if best else None,
    )


def snapshot_of(item: WatchItem) -> AnalysisResult:
    """The full analysis saved at the item's last check."""
    return AnalysisResult.model_validate_json(item.snapshot)


def summary_of(item: WatchItem) -> WatchItemSummary:
    """The card for one item. It shows the latest check: a price that was not found this time is missing."""
    latest = item.prices[-1] if item.prices else None
    return WatchItemSummary(
        id=item.id,
        url=item.url,
        title=item.title,
        brand=item.brand,
        retailer=item.retailer,
        image_url=item.image_url,
        currency=latest.currency if latest else None,
        origin_price=from_minor(latest.origin_minor) if latest else None,
        best_price=from_minor(latest.best_minor) if latest else None,
        best_retailer=latest.best_retailer if latest else None,
        saved_at=_aware(item.saved_at),
        checked_at=_aware(item.checked_at),
        history=[
            HistoryPoint(at=_aware(point.observed_at), origin=from_minor(point.origin_minor), best=from_minor(point.best_minor))
            for point in item.prices[-HISTORY_LIMIT:]
        ],
    )


class Watchlist:
    """Everything the watchlist stores. Every method that changes data commits it."""

    def __init__(self, session: Session, clock: Callable[[], datetime] = utcnow) -> None:
        self._session = session
        self._clock = clock

    # --- products ---------------------------------------------------------------------------

    def get(self, item_id: int) -> WatchItem | None:
        return self._session.get(WatchItem, item_id)

    def get_by_url(self, url: str) -> WatchItem | None:
        return self._session.scalar(select(WatchItem).where(WatchItem.url == url))

    def items(self) -> list[WatchItem]:
        """Every saved product, the most recently saved first."""
        return list(self._session.scalars(select(WatchItem).order_by(WatchItem.saved_at.desc(), WatchItem.id.desc())))

    def save(self, result: AnalysisResult) -> tuple[WatchItem, bool]:
        """Save an analysis. Saving a product that is already there counts as a new check of it.

        Returns the item and whether it was newly created.
        """
        now = self._clock()
        item = self.get_by_url(result.product.url)
        created = item is None
        if item is None:
            item = WatchItem(
                url=result.product.url,
                retailer=result.product.retailer,
                title=result.product.title[:255],
                snapshot=result.model_dump_json(),
                saved_at=_naive(now),
                checked_at=_naive(now),
            )
            self._session.add(item)
        self._apply(item, result, now)
        self._session.commit()
        return item, created

    def record(self, item: WatchItem, result: AnalysisResult) -> None:
        """Store a new check of an item: its latest analysis and a price point."""
        self._apply(item, result, self._clock())
        self._session.commit()

    def _apply(self, item: WatchItem, result: AnalysisResult, now: datetime) -> None:
        product = result.product
        item.title = product.title[:255]
        item.brand = product.brand
        item.retailer = product.retailer
        item.image_url = product.image_url
        item.snapshot = result.model_dump_json()
        item.checked_at = _naive(now)
        item.prices.append(_price_point(result, now))

    def correct_latest(self, item: WatchItem, result: AnalysisResult) -> None:
        """Store a corrected analysis (an offer was taken out) without making a new check.

        The best price of the latest check is worked out again from it, so the card agrees with the
        detail view. The check time and the older history stay as they were.
        """
        item.snapshot = result.model_dump_json()
        if item.prices:
            corrected = _price_point(result, self._clock())
            item.prices[-1].best_minor = corrected.best_minor
            item.prices[-1].best_retailer = corrected.best_retailer
        self._session.commit()

    def delete(self, item: WatchItem) -> None:
        self._session.delete(item)
        self._session.commit()

    # --- rejected offers --------------------------------------------------------------------

    def rejected_urls(self, origin_url: str) -> set[str]:
        """The offers the user rejected for this product."""
        rows = self._session.scalars(select(RejectedMatch.offer_url).where(RejectedMatch.origin_url == url_key(origin_url)))
        return set(rows)

    def reject(self, origin_url: str, offer_url: str) -> None:
        origin, offer = url_key(origin_url), url_key(offer_url)
        known = self._session.scalar(
            select(RejectedMatch.id).where(RejectedMatch.origin_url == origin, RejectedMatch.offer_url == offer)
        )
        if known is None:
            self._session.add(RejectedMatch(origin_url=origin, offer_url=offer, rejected_at=_naive(self._clock())))
            self._session.commit()

    def restore(self, origin_url: str) -> int:
        """Forget every rejection for this product. Returns how many there were."""
        outcome = self._session.execute(delete(RejectedMatch).where(RejectedMatch.origin_url == url_key(origin_url)))
        self._session.commit()
        return outcome.rowcount
