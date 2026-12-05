"""Tests for the analysis service: what is cached, for how long, and what a cached answer leaves out."""
from datetime import datetime, timezone

import pytest

from app.agents.resolver import ResolveError
from app.clients.base import ExternalServiceError
from app.events import FatalEvent, PricesEvent
from app.schemas import AnalysisResult, Offer, PricesPanel, ProductCore, ReviewsPanel, SpecsPanel
from app.service import AnalysisService, without_offers
from tests import scenario
from tests.fakes import FakeSearch, page


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make_service(search=None, llm=None, clock=None, **kwargs):
    kwargs.setdefault("ttl_seconds", 60)
    return AnalysisService(search or scenario.make_search(), llm or scenario.make_llm(), mode="demo", clock=clock or Clock(), **kwargs)


async def run(service, url=scenario.URL, **kwargs):
    return [event async for event in service.analyze(url, **kwargs)]


def panels(events):
    return {event.type: event.panel for event in events if event.type in ("prices", "reviews", "specs")}


async def test_the_second_look_at_a_product_comes_from_the_cache_and_costs_no_calls():
    llm = scenario.make_llm()
    service = make_service(llm=llm)
    first = await run(service)
    calls = len(llm.calls)
    second = await run(service)
    assert calls == 4 and len(llm.calls) == 4
    assert (first[0].cached, second[0].cached) == (False, True)
    assert panels(second) == panels(first)
    assert [event.type for event in second] == ["meta", "product", "prices", "reviews", "specs", "done"]


async def test_fresh_analyses_again_even_when_the_answer_is_remembered():
    llm = scenario.make_llm()
    service = make_service(llm=llm)
    await run(service)
    events = await run(service, fresh=True)
    assert len(llm.calls) == 8
    assert events[0].cached is False


async def test_a_remembered_answer_expires():
    llm, clock = scenario.make_llm(), Clock()
    service = make_service(llm=llm, clock=clock)
    await run(service)
    clock.now += 59
    assert service.cached(scenario.URL) is not None
    clock.now += 2
    assert service.cached(scenario.URL) is None
    assert (await run(service))[0].cached is False
    assert len(llm.calls) == 8


async def test_a_zero_lifetime_switches_the_cache_off():
    llm = scenario.make_llm()
    service = make_service(llm=llm, ttl_seconds=0)
    await run(service)
    await run(service)
    assert len(llm.calls) == 8 and service.cached(scenario.URL) is None


async def test_an_analysis_with_a_failed_panel_is_not_remembered():
    llm = scenario.make_llm(reviews=ExternalServiceError("gemini", "The AI service is unavailable."))
    service = make_service(llm=llm)
    events = await run(service)
    assert panels(events)["reviews"].status == "error"
    assert service.cached(scenario.URL) is None


async def test_a_link_that_could_not_be_read_is_not_remembered():
    service = make_service(search=FakeSearch())
    events = await run(service)
    assert isinstance(events[-1], FatalEvent)
    assert service.cached(scenario.URL) is None


async def test_the_watchlist_can_take_the_finished_result_from_the_cache():
    service = make_service()
    assert service.cached(scenario.URL) is None
    await run(service)
    result = service.cached(scenario.URL)
    assert isinstance(result, AnalysisResult)
    assert (result.product.sku, result.mode, result.prices.status) == ("CW2288-111", "demo", "ok")
    assert service.cached("https://other.example/p") is None


async def test_the_oldest_answer_is_forgotten_first_when_the_cache_is_full():
    search = scenario.make_search()
    urls = [scenario.URL, "https://www.nike.com/t/copy-2", "https://www.nike.com/t/copy-3"]
    for url in urls[1:]:
        search.pages[url] = page(url, scenario.PAGE_TEXT)
    service = make_service(search=search, max_entries=2)
    for url in urls:
        await run(service, url)
    assert service.cached(urls[0]) is None
    assert service.cached(urls[1]) is not None and service.cached(urls[2]) is not None


async def test_a_rejected_offer_is_left_out_of_a_remembered_answer_without_new_calls():
    llm = scenario.make_llm()
    service = make_service(llm=llm)
    await run(service)
    events = await run(service, exclude_urls=[scenario.FOOTLOCKER + "?utm_source=ads"])
    prices = next(event.panel for event in events if isinstance(event, PricesEvent))
    assert events[0].cached is True and len(llm.calls) == 4
    assert prices.status == "insufficient_data" and prices.offers == [] and prices.best_offer_url is None
    assert service.cached(scenario.URL).prices.offers != []  # the remembered answer itself is untouched


def offer(url, price):
    return Offer(url=url, retailer="r", title="t", price=price, currency="EUR", confidence=0.9, level="confirmed")


def result_with_offers():
    return AnalysisResult(
        product=ProductCore(url="https://shop.example/p", retailer="shop.example", title="Shirt", price=50.0, currency="EUR"),
        prices=PricesPanel(
            status="ok",
            origin_price=50.0,
            currency="EUR",
            offers=[offer("https://a.example/p", 35.0), offer("https://b.example/p", 45.0)],
            best_offer_url="https://a.example/p",
            savings=15.0,
        ),
        reviews=ReviewsPanel(status="insufficient_data"),
        specs=SpecsPanel(status="insufficient_data"),
        analyzed_at=datetime(2026, 12, 5, tzinfo=timezone.utc),
        mode="demo",
    )


def test_rejecting_the_best_offer_makes_the_next_cheapest_the_best_and_the_saving_shrinks():
    result = without_offers(result_with_offers(), ["https://a.example/p"])
    assert [o.url for o in result.prices.offers] == ["https://b.example/p"]
    assert (result.prices.best_offer_url, result.prices.savings) == ("https://b.example/p", 5.0)


def test_rejecting_every_offer_leaves_no_data():
    result = without_offers(result_with_offers(), ["https://a.example/p", "https://b.example/p"])
    assert result.prices.status == "insufficient_data"


def test_nothing_changes_when_the_rejected_link_is_not_among_the_offers():
    original = result_with_offers()
    assert without_offers(original, ["https://elsewhere.example/p"]) is original
    assert without_offers(original, []) is original


async def test_forgetting_a_link_drops_its_remembered_answer():
    service = make_service()
    await run(service)
    service.forget(scenario.URL)
    assert service.cached(scenario.URL) is None
    service.forget("https://never-seen.example/p")  # forgetting what is not there is harmless


async def test_refresh_reads_the_page_and_compares_the_shops_but_skips_reviews_and_specs():
    llm = scenario.make_llm()
    product, prices = await make_service(llm=llm).refresh(scenario.URL)
    assert product.price == 119.99 and prices.best_offer_url == scenario.FOOTLOCKER
    assert llm.tasks() == ["resolve", "prices"]


async def test_refresh_leaves_out_rejected_offers():
    _, prices = await make_service().refresh(scenario.URL, exclude_urls=[scenario.FOOTLOCKER])
    assert prices.status == "insufficient_data"


async def test_refresh_makes_the_remembered_answer_obsolete():
    service = make_service()
    await run(service)
    await service.refresh(scenario.URL)
    assert service.cached(scenario.URL) is None


async def test_refresh_lets_an_unreadable_page_rise_as_an_error():
    with pytest.raises(ResolveError):
        await make_service(search=FakeSearch()).refresh(scenario.URL)
