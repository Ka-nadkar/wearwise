"""Recorded clients: they power demo mode, and the recorder that creates the recordings.

A recording is one JSON file per sample product. It holds every external response the live
pipeline saw for that product: the pages Tavily read, the searches it ran and the structured
answers Gemini gave. Replaying them through the real agents means the verification code still
runs for real. Only the network is replaced.
"""
from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from app import limits
from app.clients.base import DemoDataMissing, ExtractedPage, LLMClient, SearchClient, SearchHit, T
from app.core.text import fold
from app.core.urls import url_key


def _query_key(query: str) -> str:
    return fold(query)


@dataclass(frozen=True)
class SampleProduct:
    """A product the demo knows. Shown as a clickable example in the interface."""

    slug: str
    label: str
    url: str


class Fixtures:
    """Every recording found in a directory."""

    def __init__(self, directory: Path | None = None) -> None:
        self.samples: list[SampleProduct] = []
        self._pages: dict[str, ExtractedPage | None] = {}  # None means "recorded as unreadable"
        self._searches: dict[str, list[SearchHit]] = {}
        self._answers: dict[tuple[str, str], dict[str, Any]] = {}
        if directory is not None and Path(directory).is_dir():
            for path in sorted(Path(directory).glob("*.json")):
                self._add(json.loads(path.read_text(encoding="utf-8")))

    def _add(self, recording: dict[str, Any]) -> None:
        product_key = url_key(recording["url"])
        self.samples.append(SampleProduct(recording["slug"], recording["label"], recording["url"]))
        for url, page in recording.get("extract", {}).items():
            self._pages[url_key(url)] = (
                None if page is None else ExtractedPage(url=url, text=page["text"], images=tuple(page.get("images", ())))
            )
        for query, hits in recording.get("search", {}).items():
            self._searches[query] = [SearchHit(**{**hit, "images": tuple(hit.get("images", ()))}) for hit in hits]
        for task, answer in recording.get("llm", {}).items():
            self._answers[(task, product_key)] = answer

    def knows_page(self, url: str) -> bool:
        return url_key(url) in self._pages

    def page(self, url: str) -> ExtractedPage | None:
        return self._pages.get(url_key(url))

    def search(self, query: str) -> list[SearchHit] | None:
        return self._searches.get(_query_key(query))

    def answer(self, task: str, subject: str) -> dict[str, Any] | None:
        return self._answers.get((task, url_key(subject)))


class RecordedSearchClient:
    """Answers searches and page reads from the recordings."""

    def __init__(self, fixtures: Fixtures) -> None:
        self._fixtures = fixtures

    async def search(
        self, query: str, *, max_results: int = 6, include_raw_content: bool = False
    ) -> list[SearchHit]:
        hits = self._fixtures.search(query)
        if hits is None:
            raise DemoDataMissing()
        return hits[:max_results]

    async def extract(self, urls: Sequence[str]) -> dict[str, ExtractedPage]:
        known = [url for url in urls if self._fixtures.knows_page(url)]
        if urls and not known:
            raise DemoDataMissing()
        pages: dict[str, ExtractedPage] = {}
        for url in known:
            page = self._fixtures.page(url)
            if page is not None:  # a page recorded as unreadable stays unreadable
                pages[url] = ExtractedPage(url=url, text=page.text, images=page.images)
        return pages


# How long each step takes, relative to the others, in a live analysis: the product is found first,
# then the details, reviews and prices arrive one after another.
_TASK_PACE = {"resolve": 1.4, "identify": 1.4, "specs": 1.6, "reviews": 2.6, "prices": 3.2}


class RecordedLLMClient:
    """Answers structured requests from the recordings.

    A recording answers at once. With ``pace_seconds`` the answers arrive at a pace like the live
    service's, so a demo shows the search the way a shopper would see it; tests replay at once.
    """

    def __init__(
        self, fixtures: Fixtures, *, pace_seconds: float = 0.0, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    ) -> None:
        self._fixtures = fixtures
        self._pace = pace_seconds
        self._sleep = sleep

    async def generate(self, *, task: str, subject: str, system: str, prompt: str, schema: type[T]) -> T:
        answer = self._fixtures.answer(task, subject)
        if answer is None:
            raise DemoDataMissing()
        if self._pace > 0:
            await self._sleep(self._pace * _TASK_PACE.get(task, 1.0))
        return schema.model_validate(answer)


def _clip(text: str | None, limit: int) -> str | None:
    return None if text is None else text[:limit]


class RecordingSearchClient:
    """Wraps a live search client and remembers everything that passes through it.

    It hands the agents the same clipped text it stores, so the model answers recorded later were
    given exactly what a replay will give them.
    """

    def __init__(self, inner: SearchClient, *, origin_url: str) -> None:
        self._inner = inner
        self._origin_key = url_key(origin_url)
        self.searches: dict[str, list[dict[str, Any]]] = {}
        self.pages: dict[str, dict[str, Any] | None] = {}

    async def search(
        self, query: str, *, max_results: int = 6, include_raw_content: bool = False
    ) -> list[SearchHit]:
        hits = await self._inner.search(query, max_results=max_results, include_raw_content=include_raw_content)
        clipped = [
            SearchHit(
                title=hit.title,
                url=hit.url,
                content=hit.content[: limits.SNIPPET_CHARS],
                # as much as any agent reads of a found page: the reviews agent or the identifier
                raw_content=_clip(hit.raw_content, max(limits.REVIEW_TEXT_CHARS, limits.IDENTIFY_TEXT_CHARS)),
                images=hit.images[: limits.MAX_PAGE_IMAGES],
            )
            for hit in hits
        ]
        self.searches[_query_key(query)] = [asdict(hit) for hit in clipped]
        return clipped

    async def extract(self, urls: Sequence[str]) -> dict[str, ExtractedPage]:
        pages = await self._inner.extract(urls)
        result: dict[str, ExtractedPage] = {}
        for url in urls:
            page = pages.get(url)
            if page is None:
                self.pages[url] = None
                continue
            limit = limits.ORIGIN_TEXT_CHARS if url_key(url) == self._origin_key else limits.CANDIDATE_TEXT_CHARS
            clipped = ExtractedPage(url=url, text=page.text[:limit], images=page.images[: limits.MAX_PAGE_IMAGES])
            self.pages[url] = {"text": clipped.text, "images": list(clipped.images)}
            result[url] = clipped
        return result


class RecordingLLMClient:
    """Wraps a live language-model client and remembers every structured answer."""

    def __init__(self, inner: LLMClient) -> None:
        self._inner = inner
        self.answers: dict[str, dict[str, Any]] = {}

    async def generate(self, *, task: str, subject: str, system: str, prompt: str, schema: type[T]) -> T:
        result = await self._inner.generate(task=task, subject=subject, system=system, prompt=prompt, schema=schema)
        self.answers[task] = result.model_dump(mode="json")
        return result


def build_recording(
    *, slug: str, label: str, url: str, recorded_on: str, search: RecordingSearchClient, llm: RecordingLLMClient
) -> dict[str, Any]:
    """Assemble the JSON document for one sample product."""
    return {
        "slug": slug,
        "label": label,
        "url": url,
        "recorded_on": recorded_on,
        "extract": search.pages,
        "search": search.searches,
        "llm": llm.answers,
    }
