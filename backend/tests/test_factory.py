from app.clients.factory import build_clients
from app.clients.live import GeminiClient, TavilySearchClient
from app.clients.recorded import RecordedLLMClient, RecordedSearchClient
from app.config import Settings


def test_demo_mode_replays_recordings(tmp_path):
    search, llm = build_clients(Settings(mode="demo", fixtures_dir=tmp_path))
    assert isinstance(search, RecordedSearchClient) and isinstance(llm, RecordedLLMClient)


def test_live_mode_talks_to_tavily_and_gemini():
    settings = Settings(mode="live", tavily_api_key="tavily-test", gemini_api_key="gemini-test")
    search, llm = build_clients(settings)
    assert isinstance(search, TavilySearchClient) and isinstance(llm, GeminiClient)


def test_a_demos_pace_reaches_the_replayed_answers(tmp_path):
    _, llm = build_clients(Settings(mode="demo", fixtures_dir=tmp_path, demo_pace_ms=900))
    assert llm._pace == 0.9
