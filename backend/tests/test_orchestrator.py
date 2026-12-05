"""Tests for the orchestrator: panels run in parallel, stream as they finish, and failures stay contained."""
import asyncio
import logging

import pytest

from app.clients.base import DemoDataMissing, ExternalServiceError, RateLimited
from app.events import DoneEvent, FatalEvent, MetaEvent, PricesEvent, ProductEvent, ReviewsEvent, SpecsEvent
from app.orchestrator import BUSY, FAILED, analyze
from tests import scenario
from tests.fakes import FakeLLM, FakeSearch


class DelayedLLM(FakeLLM):
    """A fake AI that answers each task after its own delay and notes which tasks were cancelled."""

    def __init__(self, answers, delays):
        super().__init__(answers)
        self.delays = delays
        self.cancelled: list[str] = []

    async def generate(self, *, task, subject, system, prompt, schema):
        try:
            await asyncio.sleep(self.delays.get(task, 0))
        except asyncio.CancelledError:
            self.cancelled.append(task)
            raise
        return await super().generate(task=task, subject=subject, system=system, prompt=prompt, schema=schema)


async def collect(search=None, llm=None, **kwargs):
    search = search or scenario.make_search()
    llm = llm or scenario.make_llm()
    events = [event async for event in analyze(scenario.URL, search=search, llm=llm, mode="demo", **kwargs)]
    return events, search, llm


def panel_of(events, event_class):
    return next(event.panel for event in events if isinstance(event, event_class))


async def test_a_full_analysis_streams_meta_product_three_panels_and_done():
    events, _, llm = await collect()
    assert isinstance(events[0], MetaEvent) and (events[0].url, events[0].mode, events[0].cached) == (scenario.URL, "demo", False)
    assert isinstance(events[1], ProductEvent) and events[1].product.sku == "CW2288-111"
    assert isinstance(events[-1], DoneEvent) and events[-1].mode == "demo"
    assert sorted(event.type for event in events[2:-1]) == ["prices", "reviews", "specs"]
    assert sorted(llm.tasks()) == ["prices", "resolve", "reviews", "specs"]


async def test_every_panel_holds_only_what_was_verified():
    events, _, _ = await collect()
    prices, reviews, specs = (panel_of(events, cls) for cls in (PricesEvent, ReviewsEvent, SpecsEvent))

    assert prices.status == "ok" and [o.url for o in prices.offers] == [scenario.FOOTLOCKER]
    assert (prices.best_offer_url, prices.savings) == (scenario.FOOTLOCKER, 10.0)  # the €19.99 was not on the page

    assert reviews.status == "ok" and reviews.label == "positive"
    assert (len(reviews.pros), len(reviews.cons)) == (2, 1)
    assert [s.url for s in reviews.sources] == [scenario.BLOG, scenario.FORUM]

    assert specs.status == "ok"
    assert (specs.materials, specs.sizes, specs.origin) == (["Leather upper", "rubber sole"], ["41", "42"], "Made in Vietnam")


async def test_each_panel_is_sent_as_soon_as_it_is_ready():
    llm = DelayedLLM(scenario.make_answers(), {"reviews": 0.0, "specs": 0.06, "prices": 0.12})
    events, _, _ = await collect(llm=llm)
    assert [event.type for event in events[2:-1]] == ["reviews", "specs", "prices"]


async def test_a_page_that_cannot_be_read_ends_the_stream_with_a_message_and_costs_nothing_more():
    events, _, llm = await collect(search=FakeSearch())
    assert [type(event) for event in events] == [MetaEvent, FatalEvent]
    assert "could not read that page" in events[1].message
    assert llm.calls == []


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (ExternalServiceError("tavily", "The page reader is down."), "The page reader is down."),
        (RateLimited("tavily", "HTTP 429 quota exceeded for key"), BUSY),  # technical detail stays hidden
        (DemoDataMissing(), DemoDataMissing().message),
    ],
)
async def test_a_service_failure_while_reading_the_page_is_reported_in_plain_words(error, message):
    events, _, _ = await collect(search=scenario.make_search(extract_error=error))
    assert events[-1] == FatalEvent(message=message)


async def test_an_unexpected_error_while_resolving_is_logged_and_reported_generically(caplog):
    llm = scenario.make_llm(resolve=ValueError("secret internals"))
    with caplog.at_level(logging.ERROR):
        events, _, _ = await collect(llm=llm)
    assert events[-1] == FatalEvent(message=FAILED)
    assert "Could not resolve" in caplog.text


async def test_one_failing_agent_costs_only_its_own_panel():
    llm = scenario.make_llm(reviews=ExternalServiceError("gemini", "The AI service is unavailable."))
    events, _, _ = await collect(llm=llm)
    reviews = panel_of(events, ReviewsEvent)
    assert (reviews.status, reviews.message) == ("error", "The AI service is unavailable.")
    assert panel_of(events, PricesEvent).status == "ok"
    assert panel_of(events, SpecsEvent).status == "ok"
    assert isinstance(events[-1], DoneEvent)


async def test_a_rate_limited_agent_shows_the_busy_message():
    events, _, _ = await collect(llm=scenario.make_llm(specs=RateLimited("gemini", "quota")))
    assert panel_of(events, SpecsEvent).message == BUSY


async def test_an_unexpected_agent_error_is_logged_and_never_shown(caplog):
    with caplog.at_level(logging.ERROR):
        events, _, _ = await collect(llm=scenario.make_llm(prices=RuntimeError("secret internals")))
    prices = panel_of(events, PricesEvent)
    assert (prices.status, prices.message) == ("error", FAILED)
    assert "secret internals" not in "".join(event.to_line() for event in events)
    assert "The prices agent failed" in caplog.text


async def test_closing_the_stream_early_cancels_the_agents_still_running():
    llm = DelayedLLM(scenario.make_answers(), {"prices": 5, "reviews": 5})
    stream = analyze(scenario.URL, search=scenario.make_search(), llm=llm, mode="demo")
    async for event in stream:
        if isinstance(event, SpecsEvent):
            break
    await stream.aclose()
    await asyncio.sleep(0.05)
    assert sorted(llm.cancelled) == ["prices", "reviews"]


async def test_links_the_user_rejected_are_not_offered_again():
    events, search, _ = await collect(exclude_urls=[scenario.FOOTLOCKER])
    prices = panel_of(events, PricesEvent)
    assert prices.status == "insufficient_data" and prices.offers == []
    assert scenario.FOOTLOCKER not in [url for urls in search.extractions for url in urls]
