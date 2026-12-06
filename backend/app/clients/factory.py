"""Choose the clients the app talks to: the real services, or the recordings of them."""
from __future__ import annotations

from app.clients.base import LLMClient, SearchClient
from app.clients.live import GeminiClient, TavilySearchClient
from app.clients.recorded import Fixtures, RecordedLLMClient, RecordedSearchClient
from app.config import Settings


def build_clients(settings: Settings, fixtures: Fixtures | None = None) -> tuple[SearchClient, LLMClient]:
    """Live mode talks to Tavily and Gemini. Demo mode replays recordings through the same agents."""
    if settings.mode == "live":
        return (
            TavilySearchClient(settings.tavily_api_key),
            GeminiClient(
                settings.gemini_api_key,
                settings.gemini_model,
                fallback_models=settings.gemini_fallback_models,
                max_concurrent=settings.max_concurrent_llm_calls,
            ),
        )
    fixtures = fixtures if fixtures is not None else Fixtures(settings.fixtures_dir)
    return RecordedSearchClient(fixtures), RecordedLLMClient(fixtures, pace_seconds=settings.demo_pace_ms / 1000)
