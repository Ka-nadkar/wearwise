"""Hand-written fakes for the search and AI clients.

They answer from a script and remember every call, so a test can state exactly what the outside
world said and then check what the agents did with it.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.clients.base import ExtractedPage, SearchHit
from app.core.text import fold


def page(url: str, text: str, images: Sequence[str] = ()) -> ExtractedPage:
    return ExtractedPage(url=url, text=text, images=tuple(images))


def hit(url: str, title: str, content: str = "", raw_content: str | None = None, images: Sequence[str] = ()) -> SearchHit:
    return SearchHit(title=title, url=url, content=content, raw_content=raw_content, images=tuple(images))


class FakeSearch:
    """Answers searches by keyword and page reads by exact URL."""

    def __init__(
        self,
        *,
        results: dict[str, list[SearchHit]] | None = None,
        pages: dict[str, ExtractedPage] | None = None,
        error: Exception | None = None,
        extract_error: Exception | None = None,
    ) -> None:
        self.results = results or {}  # a keyword that must appear in the query -> its hits
        self.pages = pages or {}
        self.error = error
        self.extract_error = extract_error
        self.searches: list[str] = []
        self.raw_content_asked: list[bool] = []  # one entry per search: was the full page text requested?
        self.extractions: list[list[str]] = []

    async def search(self, query: str, *, max_results: int = 6, include_raw_content: bool = False) -> list[SearchHit]:
        self.searches.append(query)
        self.raw_content_asked.append(include_raw_content)
        if self.error:
            raise self.error
        for keyword, hits in self.results.items():
            if fold(keyword) in fold(query):
                return hits[:max_results]
        return []

    async def extract(self, urls: Sequence[str]) -> dict[str, ExtractedPage]:
        self.extractions.append(list(urls))
        if self.error or self.extract_error:
            raise self.error or self.extract_error
        return {url: self.pages[url] for url in urls if url in self.pages}


class FakeLLM:
    """Returns a prepared answer per task. An answer can be an exception or a function of the prompt."""

    def __init__(self, answers: dict[str, Any] | None = None) -> None:
        self.answers = answers or {}
        self.calls: list[dict[str, Any]] = []

    async def generate(self, *, task: str, subject: str, system: str, prompt: str, schema: type) -> Any:
        self.calls.append({"task": task, "subject": subject, "system": system, "prompt": prompt, "schema": schema})
        answer = self.answers[task]
        if isinstance(answer, Exception):
            raise answer
        return answer(prompt) if callable(answer) else answer

    def tasks(self) -> list[str]:
        return [call["task"] for call in self.calls]
