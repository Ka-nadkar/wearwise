"""The two seams between the agents and the outside world, and the errors that can cross them.

Agents depend only on these interfaces. In live mode they are backed by Tavily and Gemini, in
demo mode by recorded responses, and in tests by small fakes. That is what makes the agents
testable without a network or a single API key.
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


@dataclass(frozen=True)
class SearchHit:
    """One web search result."""

    title: str
    url: str
    content: str  # the short snippet the search engine picked
    raw_content: str | None = None  # the full page text, when it was asked for
    images: tuple[str, ...] = ()  # the page's pictures, found in the full page text


@dataclass(frozen=True)
class ExtractedPage:
    """The readable text of one web page."""

    url: str
    text: str
    images: tuple[str, ...] = ()


class SearchClient(Protocol):
    """Web search and page reading (Tavily in live mode)."""

    async def search(
        self, query: str, *, max_results: int = 6, include_raw_content: bool = False
    ) -> list[SearchHit]:
        """Return the best web results for ``query``."""
        ...

    async def extract(self, urls: Sequence[str]) -> dict[str, ExtractedPage]:
        """Read pages. The result is keyed by the requested URL; pages that cannot be read are missing."""
        ...


class LLMClient(Protocol):
    """Structured answers from a language model (Gemini in live mode)."""

    async def generate(
        self, *, task: str, subject: str, system: str, prompt: str, schema: type[T]
    ) -> T:
        """Answer ``prompt`` as an instance of ``schema``.

        ``task`` names the step (for example "resolve") and ``subject`` is the product URL the call
        is about. Live clients use them for logging, recorded clients to find the right answer.
        """
        ...


class ExternalServiceError(Exception):
    """A service we depend on failed. The message is safe to show to a user."""

    def __init__(self, service: str, message: str) -> None:
        super().__init__(message)
        self.service = service
        self.message = message


class RateLimited(ExternalServiceError):
    """A service refused the call because a quota or rate limit is used up."""


class DemoDataMissing(ExternalServiceError):
    """Demo mode was asked for something that was never recorded."""

    def __init__(
        self,
        message: str = "This demo only knows its example products. Pick one of them to see how Wearwise works.",
    ) -> None:
        super().__init__("demo", message)
