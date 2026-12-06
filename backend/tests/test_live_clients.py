"""Tests for the live clients, using fake SDK clients so nothing touches the network."""
import asyncio
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel
from tavily import errors as tavily_errors

from app import limits
from app.clients.base import ExternalServiceError, RateLimited
from app.clients.live import GeminiClient, TavilySearchClient


class Verdict(BaseModel):
    word: str
    confidence: float


# ---------------------------------------------------------------- Tavily


class FakeTavily:
    def __init__(self, search_response=None, extract_response=None, error=None):
        self.search_response = search_response or {}
        self.extract_response = extract_response or {}
        self.error = error
        self.search_options = None
        self.extract_options = None

    async def search(self, query, **options):
        self.search_options = options
        if self.error:
            raise self.error
        return self.search_response

    async def extract(self, urls, **options):
        self.extract_options = options
        if self.error:
            raise self.error
        return self.extract_response


async def test_search_maps_results_and_asks_for_raw_content_only_when_needed():
    fake = FakeTavily(
        search_response={"results": [{"title": "T", "url": "https://a.example/p", "content": "snippet", "raw_content": "full"}, {"url": ""}]}
    )
    client = TavilySearchClient("key", client=fake)
    hits = await client.search("nike air force", max_results=3, include_raw_content=True)
    assert [(h.title, h.url, h.content, h.raw_content) for h in hits] == [("T", "https://a.example/p", "snippet", "full")]
    assert fake.search_options["include_raw_content"] == "markdown"
    assert fake.search_options["max_results"] == 3
    await client.search("again")
    assert "include_raw_content" not in fake.search_options


async def test_extract_keys_pages_by_the_requested_url_even_if_the_response_url_differs():
    fake = FakeTavily(
        extract_response={
            "results": [{"url": "https://shop.example/p/1?utm_source=x#top", "raw_content": "Linen shirt 39,90 €", "images": ["https://img/1.jpg"]}]
        }
    )
    pages = await TavilySearchClient("key", client=fake).extract(["https://shop.example/p/1"])
    assert pages["https://shop.example/p/1"].text == "Linen shirt 39,90 €"
    assert pages["https://shop.example/p/1"].images == ("https://img/1.jpg",)


async def test_pages_are_read_with_the_advanced_reader_unless_told_otherwise():
    fake = FakeTavily(extract_response={"results": [{"url": "https://shop.example/p", "raw_content": "Linen shirt 39,90 €"}]})
    await TavilySearchClient("key", client=fake).extract(["https://shop.example/p"])
    assert fake.extract_options["extract_depth"] == "advanced"  # the basic reader misses prices on script-built pages
    await TavilySearchClient("key", client=fake, extract_depth="basic").extract(["https://shop.example/p"])
    assert fake.extract_options["extract_depth"] == "basic"


async def test_extract_falls_back_to_request_order_when_nothing_failed():
    fake = FakeTavily(extract_response={"results": [{"url": "https://redirected.example/a", "raw_content": "A"}, {"url": "https://redirected.example/b", "raw_content": "B"}]})
    pages = await TavilySearchClient("key", client=fake).extract(["https://one.example/a", "https://two.example/b"])
    assert {url: page.text for url, page in pages.items()} == {"https://one.example/a": "A", "https://two.example/b": "B"}


async def test_extract_leaves_out_pages_that_could_not_be_read():
    fake = FakeTavily(extract_response={"results": [{"url": "https://a.example/x", "raw_content": "  "}], "failed_results": [{"url": "https://b.example/y"}]})
    pages = await TavilySearchClient("key", client=fake).extract(["https://a.example/x", "https://b.example/y"])
    assert pages == {}


async def test_page_text_arrives_without_images_and_link_addresses():
    fake = FakeTavily(
        search_response={"results": [{"title": "T", "url": "https://a.example/p", "content": "snippet", "raw_content": "![x](https://i.example/1.jpg) [Review](https://a.example/r) Great"}]},
        extract_response={"results": [{"url": "https://shop.example/p", "raw_content": "![x](https://i.example/1.jpg)\n[Men](https://shop.example/men) €99.99", "images": ["https://i.example/1.jpg"]}]},
    )
    client = TavilySearchClient("key", client=fake)
    hits = await client.search("q", include_raw_content=True)
    pages = await client.extract(["https://shop.example/p"])
    assert hits[0].raw_content == "Review Great"
    assert hits[0].images == ("https://i.example/1.jpg",)  # a found page's pictures travel separately too
    assert pages["https://shop.example/p"].text == "Men €99.99"
    assert pages["https://shop.example/p"].images == ("https://i.example/1.jpg",)  # the addresses still travel separately


async def test_pictures_in_the_markdown_are_kept_when_tavily_lists_no_images():
    fake = FakeTavily(
        extract_response={"results": [{"url": "https://shop.example/p", "raw_content": "![a](https://i.example/1.jpg)\nSamba OG €99.99\n![b](https://i.example/2.jpg)", "images": []}]}
    )
    pages = await TavilySearchClient("key", client=fake).extract(["https://shop.example/p"])
    assert pages["https://shop.example/p"].images == ("https://i.example/1.jpg", "https://i.example/2.jpg")


async def test_tavilys_own_image_list_comes_first_without_repeats_and_is_capped():
    markdown = "Samba OG €99.99\n" + "\n".join(f"![p](https://i.example/{n}.jpg)" for n in range(40))
    fake = FakeTavily(
        extract_response={"results": [{"url": "https://shop.example/p", "raw_content": markdown, "images": ["https://i.example/5.jpg", "https://cdn.example/main.jpg"]}]}
    )
    images = (await TavilySearchClient("key", client=fake).extract(["https://shop.example/p"]))["https://shop.example/p"].images
    assert images[:3] == ("https://i.example/5.jpg", "https://cdn.example/main.jpg", "https://i.example/0.jpg")
    assert len(images) == len(set(images)) == limits.MAX_PAGE_IMAGES


async def test_a_page_that_is_nothing_but_pictures_counts_as_unreadable():
    fake = FakeTavily(extract_response={"results": [{"url": "https://a.example/x", "raw_content": "![a](https://i.example/1.jpg)\n![b](https://i.example/2.jpg)"}]})
    assert await TavilySearchClient("key", client=fake).extract(["https://a.example/x"]) == {}


async def test_extract_of_no_urls_makes_no_call():
    assert await TavilySearchClient("key", client=FakeTavily(error=RuntimeError("must not be called"))).extract([]) == {}


async def test_tavily_quota_errors_become_rate_limited():
    client = TavilySearchClient("key", client=FakeTavily(error=tavily_errors.UsageLimitExceededError("limit")))
    with pytest.raises(RateLimited):
        await client.search("x")


async def test_other_tavily_errors_become_external_service_errors():
    client = TavilySearchClient("key", client=FakeTavily(error=ConnectionError("boom")))
    with pytest.raises(ExternalServiceError) as caught:
        await client.search("x")
    assert not isinstance(caught.value, RateLimited)
    assert "ConnectionError" in caught.value.message


# ---------------------------------------------------------------- Gemini


def api_error(code):
    return genai_errors.ClientError(code, {"error": {"message": "x", "status": "STATUS"}})


def answer(text='{"word": "OK", "confidence": 0.9}', parsed=None):
    return SimpleNamespace(parsed=parsed, text=text)


class FakeGemini:
    """Plays a script of answers and errors, one per call, and records which model was used."""

    def __init__(self, script, delay=0.0):
        self.script = list(script)
        self.models_used = []
        self.running = 0
        self.max_running = 0
        self.delay = delay
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._generate))

    async def _generate(self, *, model, contents, config):
        self.models_used.append(model)
        self.running += 1
        self.max_running = max(self.max_running, self.running)
        try:
            if self.delay:
                await asyncio.sleep(self.delay)
            step = self.script.pop(0)
            if isinstance(step, Exception):
                raise step
            return step
        finally:
            self.running -= 1


def make_client(script, models=("primary", "backup"), **kwargs):
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    fake = FakeGemini(script, delay=kwargs.pop("delay", 0.0))
    client = GeminiClient("key", models[0], models[1:], client=fake, sleep=sleep, **kwargs)
    return client, fake, waits


async def call(client):
    return await client.generate(task="t", subject="https://x.example/p", system="s", prompt="p", schema=Verdict)


async def test_a_parsed_answer_is_returned_as_it_is():
    parsed = Verdict(word="OK", confidence=0.5)
    client, _, _ = make_client([answer(parsed=parsed)])
    assert await call(client) is parsed


async def test_json_text_is_validated_when_the_sdk_did_not_parse_it():
    client, _, _ = make_client([answer()])
    assert await call(client) == Verdict(word="OK", confidence=0.9)


async def test_a_busy_model_is_retried_with_backoff_before_succeeding():
    client, fake, waits = make_client([api_error(429), answer()])
    assert (await call(client)).word == "OK"
    assert fake.models_used == ["primary", "primary"]
    assert waits == [1.0]


async def test_the_next_model_is_used_when_retries_run_out():
    client, fake, _ = make_client([api_error(503), api_error(503), api_error(503), answer()])
    assert (await call(client)).word == "OK"
    assert fake.models_used == ["primary", "primary", "primary", "backup"]


async def test_an_unknown_model_moves_on_immediately():
    client, fake, waits = make_client([api_error(404), answer()])
    assert (await call(client)).word == "OK"
    assert fake.models_used == ["primary", "backup"]
    assert waits == []


async def test_a_rejected_request_is_not_retried():
    client, fake, _ = make_client([api_error(400)])
    with pytest.raises(ExternalServiceError) as caught:
        await call(client)
    assert "400" in caught.value.message
    assert fake.models_used == ["primary"]


async def test_running_out_of_models_while_rate_limited_raises_rate_limited():
    client, _, _ = make_client([api_error(429)] * 6)
    with pytest.raises(RateLimited):
        await call(client)


async def test_unusable_answers_end_in_an_external_service_error():
    client, _, _ = make_client([answer(text=""), answer(text="not json"), answer(text="{}")] * 2)
    with pytest.raises(ExternalServiceError) as caught:
        await call(client)
    assert not isinstance(caught.value, RateLimited)


async def test_concurrent_calls_are_limited():
    client, fake, _ = make_client([answer() for _ in range(6)], max_concurrent=2, delay=0.01)
    await asyncio.gather(*(call(client) for _ in range(6)))
    assert fake.max_running == 2
