"""Tests for the recorded clients (demo mode) and the recorder that creates the recordings."""
import json

import pytest

from app import limits
from app.clients.base import DemoDataMissing, ExtractedPage, SearchHit
from app.clients.recorded import (
    Fixtures,
    RecordedLLMClient,
    RecordedSearchClient,
    RecordingLLMClient,
    RecordingSearchClient,
    build_recording,
)
from app.llm_schemas import OfferProposal, OfferProposals, ProductExtraction

PRODUCT_URL = "https://shop.example/p/linen-shirt"


@pytest.fixture
def fixtures(tmp_path):
    recording = {
        "slug": "linen-shirt",
        "label": "Linen shirt",
        "url": PRODUCT_URL,
        "extract": {
            PRODUCT_URL: {"text": "Linen shirt 39,90 €", "images": ["https://img.example/1.jpg"]},
            "https://other.example/broken": None,
        },
        "search": {
            "linen shirt buy": [
                {"title": "A", "url": "https://a.example", "content": "a", "raw_content": None},
                {"title": "B", "url": "https://b.example", "content": "b", "raw_content": "full b"},
            ]
        },
        "llm": {
            "prices": {"offers": [{"candidate_id": 1, "same_product": True, "price_text": "35 €"}]},
            "resolve": {
                "is_product_page": True, "title": "Linen shirt", "brand": None, "category": None,
                "color": None, "sku": None, "price_text": "39,90 €", "image_url": None,
            },
        },
    }
    (tmp_path / "linen-shirt.json").write_text(json.dumps(recording), encoding="utf-8")
    return Fixtures(tmp_path)


def test_fixtures_list_their_sample_products(fixtures):
    assert [(s.slug, s.label, s.url) for s in fixtures.samples] == [("linen-shirt", "Linen shirt", PRODUCT_URL)]


def test_a_missing_directory_gives_empty_fixtures(tmp_path):
    assert Fixtures(tmp_path / "nope").samples == []
    assert Fixtures(None).samples == []


async def test_search_replays_a_recorded_query_in_any_spelling(fixtures):
    client = RecordedSearchClient(fixtures)
    hits = await client.search("  Linen   SHIRT buy ", max_results=1)
    assert [hit.title for hit in hits] == ["A"]


async def test_search_of_an_unknown_query_says_the_demo_does_not_know_it(fixtures):
    with pytest.raises(DemoDataMissing):
        await RecordedSearchClient(fixtures).search("something else")


async def test_extract_replays_pages_and_keeps_unreadable_pages_unreadable(fixtures):
    client = RecordedSearchClient(fixtures)
    pages = await client.extract([PRODUCT_URL + "?utm_source=x", "https://other.example/broken"])
    assert list(pages) == [PRODUCT_URL + "?utm_source=x"]
    assert pages[PRODUCT_URL + "?utm_source=x"].text == "Linen shirt 39,90 €"
    assert await client.extract(["https://other.example/broken"]) == {}


async def test_extract_skips_unknown_pages_but_fails_when_none_is_known(fixtures):
    client = RecordedSearchClient(fixtures)
    assert list(await client.extract([PRODUCT_URL, "https://unknown.example/x"])) == [PRODUCT_URL]
    with pytest.raises(DemoDataMissing):
        await client.extract(["https://unknown.example/x"])


async def test_llm_replays_a_recorded_answer_as_the_requested_schema(fixtures):
    client = RecordedLLMClient(fixtures)
    result = await client.generate(task="prices", subject=PRODUCT_URL, system="", prompt="", schema=OfferProposals)
    assert result == OfferProposals(offers=[OfferProposal(candidate_id=1, same_product=True, price_text="35 €")])


async def test_llm_for_an_unknown_product_or_task_fails(fixtures):
    client = RecordedLLMClient(fixtures)
    with pytest.raises(DemoDataMissing):
        await client.generate(task="prices", subject="https://unknown.example/x", system="", prompt="", schema=OfferProposals)
    with pytest.raises(DemoDataMissing):
        await client.generate(task="reviews", subject=PRODUCT_URL, system="", prompt="", schema=OfferProposals)


class FakeLiveSearch:
    async def search(self, query, *, max_results=6, include_raw_content=False):
        images = tuple(f"https://a.example/{n}.jpg" for n in range(30))
        return [SearchHit(title="T", url="https://a.example", content="c" * 5000, raw_content="r" * 20000, images=images)]

    async def extract(self, urls):
        text = "p" * (limits.ORIGIN_TEXT_CHARS * 2)  # longer than any page limit
        return {url: ExtractedPage(url=url, text=text, images=tuple(f"i{n}" for n in range(30))) for url in urls if "ok" in url}


class FakeLiveLLM:
    async def generate(self, *, task, subject, system, prompt, schema):
        return OfferProposals(offers=[OfferProposal(candidate_id=0, same_product=False, price_text=None)])


async def test_recording_clips_text_and_replays_exactly_what_the_agents_saw(tmp_path):
    origin = "https://ok.example/origin"
    search = RecordingSearchClient(FakeLiveSearch(), origin_url=origin)
    llm = RecordingLLMClient(FakeLiveLLM())

    hits = await search.search("Some Query", include_raw_content=True)
    pages = await search.extract([origin, "https://ok.example/other", "https://down.example/x"])
    answer = await llm.generate(task="prices", subject=origin, system="s", prompt="p", schema=OfferProposals)

    assert len(hits[0].content) == limits.SNIPPET_CHARS
    assert len(hits[0].raw_content) == max(limits.REVIEW_TEXT_CHARS, limits.IDENTIFY_TEXT_CHARS)
    assert len(hits[0].images) == limits.MAX_PAGE_IMAGES
    assert len(pages[origin].text) == limits.ORIGIN_TEXT_CHARS
    assert len(pages["https://ok.example/other"].text) == limits.CANDIDATE_TEXT_CHARS
    assert len(pages[origin].images) == limits.MAX_PAGE_IMAGES

    recording = build_recording(slug="s", label="S", url=origin, recorded_on="2026-12-05", search=search, llm=llm)
    (tmp_path / "s.json").write_text(json.dumps(recording), encoding="utf-8")
    replay = Fixtures(tmp_path)

    replayed_hits = await RecordedSearchClient(replay).search("some query")
    replayed_pages = await RecordedSearchClient(replay).extract([origin, "https://down.example/x"])
    replayed_answer = await RecordedLLMClient(replay).generate(task="prices", subject=origin, system="", prompt="", schema=OfferProposals)
    assert replayed_hits == hits
    assert replayed_pages[origin] == pages[origin]
    assert "https://down.example/x" not in replayed_pages
    assert replayed_answer == answer


async def test_a_paced_demo_answers_the_slower_steps_later(fixtures):
    waits = []

    async def note(seconds):
        waits.append(seconds)

    client = RecordedLLMClient(fixtures, pace_seconds=1.0, sleep=note)
    await client.generate(task="resolve", subject=PRODUCT_URL, system="", prompt="", schema=ProductExtraction)
    await client.generate(task="prices", subject=PRODUCT_URL, system="", prompt="", schema=OfferProposals)
    assert len(waits) == 2 and waits[0] < waits[1]  # the product first, the prices last, as in a live run


async def test_an_unpaced_replay_never_waits(fixtures):
    async def refuse(seconds):
        raise AssertionError("an unpaced replay must not wait")

    client = RecordedLLMClient(fixtures, sleep=refuse)
    await client.generate(task="prices", subject=PRODUCT_URL, system="", prompt="", schema=OfferProposals)
