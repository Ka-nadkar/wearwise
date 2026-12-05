"""Tests for the watchlist storage: price history, last-known prices and remembered rejections."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.db import PricePoint
from app.repository import Watchlist, from_minor, snapshot_of, summary_of, to_minor
from app.schemas import AnalysisResult, Offer, PricesPanel, ProductCore, ReviewsPanel, SpecsPanel

URL = "https://www.nike.com/t/air-force-1-07-mens-shoes"
OFFER = "https://www.footlocker.example/af1"
START = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


class Clock:
    """A clock that is one hour later every time it is read."""

    def __init__(self):
        self.moment = START - timedelta(hours=1)

    def __call__(self):
        self.moment += timedelta(hours=1)
        return self.moment


def make_result(*, origin=119.99, best=109.99, title="Nike Air Force 1 '07 Men's Shoes", url=URL) -> AnalysisResult:
    offers = (
        [Offer(url=OFFER, retailer="footlocker.example", title="AF1", price=best, currency="EUR", confidence=0.95, level="confirmed")]
        if best is not None
        else []
    )
    return AnalysisResult(
        product=ProductCore(
            url=url,
            retailer="nike.com",
            title=title,
            brand="Nike",
            price=origin,
            currency="EUR" if origin is not None else None,
            price_verified=origin is not None,
        ),
        prices=PricesPanel(
            status="ok" if offers else "insufficient_data",
            origin_price=origin,
            currency="EUR",
            offers=offers,
            best_offer_url=OFFER if offers else None,
        ),
        reviews=ReviewsPanel(status="insufficient_data"),
        specs=SpecsPanel(status="insufficient_data"),
        analyzed_at=START,
        mode="demo",
    )


def history(summary):
    return [(point.origin, point.best) for point in summary.history]


def test_prices_survive_the_trip_through_whole_cents():
    assert to_minor(119.99, "EUR") == 11999
    assert to_minor(0.1 + 0.2, "EUR") == 30  # not 30.000000000000004
    assert from_minor(11999) == 119.99
    assert from_minor(None) is None


def test_saving_a_product_stores_it_with_its_first_price_check(session):
    item, created = Watchlist(session, Clock()).save(make_result())
    summary = summary_of(item)
    assert created is True
    assert (summary.title, summary.brand, summary.retailer, summary.url) == ("Nike Air Force 1 '07 Men's Shoes", "Nike", "nike.com", URL)
    assert (summary.origin_price, summary.best_price, summary.best_retailer, summary.currency) == (119.99, 109.99, "footlocker.example", "EUR")
    assert history(summary) == [(119.99, 109.99)]
    assert summary.saved_at == START and summary.checked_at == START  # handed out as aware UTC


def test_saving_the_same_product_again_is_a_new_check_and_not_a_duplicate(session):
    watchlist = Watchlist(session, Clock())
    first, _ = watchlist.save(make_result(origin=119.99, best=109.99))
    second, created = watchlist.save(make_result(origin=99.99, best=94.99))
    summary = summary_of(second)
    assert created is False and second.id == first.id and len(watchlist.items()) == 1
    assert history(summary) == [(119.99, 109.99), (99.99, 94.99)]
    assert (summary.saved_at, summary.checked_at) == (START, START + timedelta(hours=1))


def test_a_check_without_any_verified_price_still_leaves_a_gap_in_the_history(session):
    item, _ = Watchlist(session, Clock()).save(make_result(origin=None, best=None))
    summary = summary_of(item)
    assert history(summary) == [(None, None)]
    assert (summary.origin_price, summary.best_price, summary.currency) == (None, None, None)


def test_a_price_missing_from_the_latest_check_is_missing_on_the_card_not_an_older_one(session):
    watchlist = Watchlist(session, Clock())
    item, _ = watchlist.save(make_result(origin=50.0, best=40.0))
    watchlist.record(item, make_result(origin=None, best=38.0))
    summary = summary_of(item)
    assert (summary.origin_price, summary.best_price) == (None, 38.0)
    assert history(summary) == [(50.0, 40.0), (None, 38.0)]


def test_correcting_the_latest_check_drops_a_rejected_offer_without_making_a_new_check(session):
    watchlist = Watchlist(session, Clock())
    item, _ = watchlist.save(make_result(origin=100.0, best=90.0))
    checked = summary_of(item).checked_at
    watchlist.correct_latest(item, make_result(origin=100.0, best=None))
    summary = summary_of(item)
    assert (summary.origin_price, summary.best_price, summary.best_retailer) == (100.0, None, None)
    assert history(summary) == [(100.0, None)]  # fixed in place, no extra point
    assert summary.checked_at == checked
    assert snapshot_of(item).prices.offers == []


def test_recording_a_check_updates_the_saved_analysis_and_the_check_time(session):
    watchlist = Watchlist(session, Clock())
    item, _ = watchlist.save(make_result(title="Old title"))
    watchlist.record(item, make_result(title="New title", origin=100.0, best=None))
    assert (item.title, snapshot_of(item).product.title) == ("New title", "New title")
    assert summary_of(item).checked_at == START + timedelta(hours=1)
    assert snapshot_of(item).prices.status == "insufficient_data"


def test_the_history_is_oldest_first_and_limited_to_the_last_sixty_checks(session):
    watchlist = Watchlist(session, Clock())
    item, _ = watchlist.save(make_result(origin=100.0, best=None))
    for n in range(70):
        watchlist.record(item, make_result(origin=100.0 + n, best=None))
    points = summary_of(item).history
    assert len(points) == 60
    assert (points[0].origin, points[-1].origin) == (110.0, 169.0)
    assert [p.at for p in points] == sorted(p.at for p in points)


def test_products_come_newest_first(session):
    watchlist = Watchlist(session, Clock())
    for name in ("first", "second", "third"):
        watchlist.save(make_result(title=name, url=f"https://shop.example/{name}"))
    assert [item.title for item in watchlist.items()] == ["third", "second", "first"]


def test_deleting_a_product_deletes_its_price_history_too(session):
    watchlist = Watchlist(session, Clock())
    item, _ = watchlist.save(make_result())
    watchlist.record(item, make_result(origin=100.0))
    watchlist.delete(item)
    assert watchlist.items() == [] and watchlist.get(item.id) is None
    assert session.scalar(select(func.count()).select_from(PricePoint)) == 0


def test_a_product_can_be_found_by_id_and_by_link(session):
    watchlist = Watchlist(session, Clock())
    item, _ = watchlist.save(make_result())
    assert watchlist.get(item.id) is item and watchlist.get_by_url(URL) is item
    assert watchlist.get(999) is None and watchlist.get_by_url("https://nope.example/p") is None


def test_a_rejected_offer_is_remembered_per_product_whatever_the_tracking_parameters(session):
    watchlist = Watchlist(session, Clock())
    watchlist.reject(URL, OFFER + "?utm_source=ads")
    watchlist.reject(URL, OFFER)  # the same offer again: still one rejection
    watchlist.reject("https://other.example/p", "https://x.example/y")
    assert watchlist.rejected_urls(URL) == {OFFER}
    assert watchlist.rejected_urls(URL + "?utm_campaign=x") == {OFFER}
    assert watchlist.rejected_urls("https://nobody.example/p") == set()


def test_restoring_forgets_the_rejections_of_one_product_only(session):
    watchlist = Watchlist(session, Clock())
    watchlist.reject(URL, OFFER)
    watchlist.reject(URL, "https://second.example/af1")
    watchlist.reject("https://other.example/p", "https://x.example/y")
    assert watchlist.restore(URL) == 2
    assert watchlist.rejected_urls(URL) == set()
    assert watchlist.rejected_urls("https://other.example/p") == {"https://x.example/y"}
    assert watchlist.restore(URL) == 0
