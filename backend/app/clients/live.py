"""Live clients: Tavily for web search and page reading, Gemini for structured answers.

Both wrap their official SDK and translate its failures into the two errors the agents know,
``RateLimited`` and ``ExternalServiceError``. The wrappers accept an injected SDK client, which
is how the tests exercise the retry logic without a network.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, TypeVar

import httpx
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import ValidationError
from tavily import AsyncTavilyClient
from tavily import errors as tavily_errors

from app import limits
from app.clients.base import ExternalServiceError, ExtractedPage, RateLimited, SearchHit, T
from app.core.text import clean_page_text, markdown_image_urls
from app.core.urls import url_key

log = logging.getLogger(__name__)
R = TypeVar("R")


class TavilySearchClient:
    """Web search and page extraction through Tavily.

    Pages are read with Tavily's "advanced" extraction by default. The basic reader returns only
    what the server sends, so on shops that build the page in the browser it misses the price and
    the style code: Nike's product page came back with neither, and the same page read with the
    advanced reader had both.
    """

    def __init__(self, api_key: str, client: Any | None = None, *, extract_depth: str = "advanced") -> None:
        self._client = client if client is not None else AsyncTavilyClient(api_key=api_key)
        self._extract_depth = extract_depth

    async def search(
        self, query: str, *, max_results: int = 6, include_raw_content: bool = False
    ) -> list[SearchHit]:
        options: dict[str, Any] = {"search_depth": "basic", "topic": "general", "max_results": max_results, "timeout": 30}
        if include_raw_content:
            options["include_raw_content"] = "markdown"
        response = await self._guard(self._client.search(query, **options))
        return [
            SearchHit(
                title=item.get("title") or "",
                url=item["url"],
                content=item.get("content") or "",
                raw_content=clean_page_text(item.get("raw_content")) or None,
                images=tuple(markdown_image_urls(item.get("raw_content"), limit=limits.MAX_PAGE_IMAGES)),
            )
            for item in response.get("results", [])
            if item.get("url")
        ]

    async def extract(self, urls: Sequence[str]) -> dict[str, ExtractedPage]:
        wanted = list(dict.fromkeys(urls))
        if not wanted:
            return {}
        response = await self._guard(
            self._client.extract(
                urls=wanted, extract_depth=self._extract_depth, format="markdown", include_images=True, timeout=60
            )
        )
        results = response.get("results", [])
        by_key = {url_key(url): url for url in wanted}
        pages: dict[str, ExtractedPage] = {}
        for position, item in enumerate(results):
            requested = by_key.get(url_key(item.get("url", "")))
            if requested is None and len(results) == len(wanted):
                requested = wanted[position]  # nothing failed, so the order is the request order
            markdown = item.get("raw_content")
            text = clean_page_text(markdown)
            if requested is not None and text:
                # Tavily's own list of images first, then every picture found in the markdown.
                images = dict.fromkeys([*(item.get("images") or ()), *markdown_image_urls(markdown, limit=limits.MAX_PAGE_IMAGES)])
                pages[requested] = ExtractedPage(url=requested, text=text, images=tuple(images)[: limits.MAX_PAGE_IMAGES])
        return pages

    @staticmethod
    async def _guard(call: Awaitable[R]) -> R:
        try:
            return await call
        except tavily_errors.UsageLimitExceededError as exc:
            raise RateLimited("tavily", "The search service has reached its usage limit.") from exc
        except (
            tavily_errors.InvalidAPIKeyError,
            tavily_errors.MissingAPIKeyError,
            tavily_errors.ForbiddenError,
        ) as exc:
            raise ExternalServiceError("tavily", "The search service rejected the API key.") from exc
        except Exception as exc:  # network trouble, timeouts, bad requests
            raise ExternalServiceError("tavily", f"The search service failed ({type(exc).__name__}).") from exc


class _BadAnswer(Exception):
    """Gemini answered, but not with usable JSON."""


RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
BACKOFF_SECONDS = (1.0, 3.0)  # waits between the attempts on one model


class GeminiClient:
    """Structured answers from Gemini.

    Calls are limited to ``max_concurrent`` at a time, which keeps three parallel agents inside a
    free-tier rate limit. A busy or unknown model is retried and then replaced by the next model
    in the fallback list.
    """

    def __init__(
        self,
        api_key: str,
        model: str,
        fallback_models: Sequence[str] = (),
        *,
        max_concurrent: int = 3,
        timeout_seconds: int = 60,
        client: Any | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._client = (
            client
            if client is not None
            else genai.Client(api_key=api_key, http_options=genai_types.HttpOptions(timeout=timeout_seconds * 1000))
        )
        self._models = tuple(dict.fromkeys((model, *fallback_models)))
        self._gate = asyncio.Semaphore(max_concurrent)
        self._sleep = sleep

    async def generate(self, *, task: str, subject: str, system: str, prompt: str, schema: type[T]) -> T:
        config = genai_types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.1,
        )
        rate_limited = False
        async with self._gate:
            for model in self._models:
                for attempt in range(len(BACKOFF_SECONDS) + 1):
                    try:
                        response = await self._client.aio.models.generate_content(
                            model=model, contents=prompt, config=config
                        )
                        return self._parse(response, schema)
                    except genai_errors.APIError as exc:
                        status = getattr(exc, "code", None)
                        log.warning("gemini %s (%s) on %s: HTTP %s", task, subject, model, status)
                        if status == 404:
                            break  # this model does not exist for the key: try the next one
                        if status not in RETRYABLE_STATUS:
                            raise ExternalServiceError("gemini", f"The AI service rejected the request (HTTP {status}).") from exc
                        rate_limited = status == 429
                    except (httpx.TransportError, asyncio.TimeoutError) as exc:
                        log.warning("gemini %s (%s) on %s: %s", task, subject, model, type(exc).__name__)
                        rate_limited = False
                    except _BadAnswer as exc:
                        log.warning("gemini %s (%s) on %s: unusable answer (%s)", task, subject, model, exc)
                        rate_limited = False
                    if attempt < len(BACKOFF_SECONDS):
                        await self._sleep(BACKOFF_SECONDS[attempt])
        if rate_limited:
            raise RateLimited("gemini", "The AI service is busy right now. Please try again in a minute.")
        raise ExternalServiceError("gemini", "The AI service did not give a usable answer.")

    @staticmethod
    def _parse(response: Any, schema: type[T]) -> T:
        parsed = getattr(response, "parsed", None)
        if isinstance(parsed, schema):
            return parsed
        text = getattr(response, "text", None)
        if not text:
            raise _BadAnswer("empty answer")
        try:
            return schema.model_validate_json(text)
        except ValidationError as exc:
            raise _BadAnswer("answer does not match the schema") from exc
