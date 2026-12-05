"""Smoke tests against the real services.

They are left out of the normal run because they need keys and use a little of their quotas. Run
them from the repository root, with real keys in ``.env``, when something about the live clients is
in doubt::

    python -m pytest backend -m live
"""
import pytest
from pydantic import BaseModel

from app.clients.factory import build_clients
from app.config import load_settings

pytestmark = pytest.mark.live


class Answer(BaseModel):
    word: str  # no default: Gemini's structured output does not accept schemas with defaults


@pytest.fixture(scope="module")
def clients():
    settings = load_settings()
    if settings.mode != "live":
        pytest.skip("needs TAVILY_API_KEY and GEMINI_API_KEY in .env")
    return build_clients(settings)


async def test_gemini_answers_in_the_requested_structure(clients):
    _, llm = clients
    answer = await llm.generate(
        task="smoke", subject="smoke test", system="You answer with JSON only.", prompt="Set word to the single word OK.", schema=Answer
    )
    assert answer.word.strip().lower().startswith("ok")


async def test_tavily_finds_pages_and_reads_one(clients):
    search, _ = clients
    hits = await search.search("Nike Air Force 1 07 CW2288-111", max_results=3)
    assert hits and all(hit.url.startswith("http") for hit in hits)
    pages = await search.extract([hits[0].url])
    assert not pages or next(iter(pages.values())).text  # a shop may block readers, but never returns an empty page
