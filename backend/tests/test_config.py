"""Tests for how settings and the run mode are derived from the environment."""
import pytest

from app.config import DEFAULT_DEMO_PACE_MS, DEFAULT_FALLBACK_MODELS, DEFAULT_MODEL, REPO_ROOT, ConfigError, load_settings

KEYS = {"TAVILY_API_KEY": "tvly-test", "GEMINI_API_KEY": "gem-test"}


def test_auto_mode_is_demo_without_keys():
    assert load_settings({}).mode == "demo"


def test_auto_mode_is_demo_when_only_one_key_is_set():
    assert load_settings({"TAVILY_API_KEY": "tvly-test"}).mode == "demo"


def test_auto_mode_is_live_with_both_keys():
    assert load_settings(KEYS).mode == "live"


def test_demo_can_be_forced_even_with_keys():
    assert load_settings({**KEYS, "WEARWISE_MODE": "demo"}).mode == "demo"


def test_live_without_keys_fails_with_a_helpful_message():
    with pytest.raises(ConfigError, match="TAVILY_API_KEY and GEMINI_API_KEY"):
        load_settings({"WEARWISE_MODE": "live"})


def test_unknown_mode_is_rejected():
    with pytest.raises(ConfigError, match="auto, live or demo"):
        load_settings({"WEARWISE_MODE": "fast"})


def test_model_defaults_and_overrides():
    defaults = load_settings({})
    assert defaults.gemini_model == DEFAULT_MODEL
    assert defaults.gemini_fallback_models == DEFAULT_FALLBACK_MODELS
    custom = load_settings({"GEMINI_MODEL": "gemini-x", "GEMINI_FALLBACK_MODELS": "a, b ,,c"})
    assert custom.gemini_model == "gemini-x"
    assert custom.gemini_fallback_models == ("a", "b", "c")


def test_fallback_models_can_be_switched_off():
    assert load_settings({"GEMINI_FALLBACK_MODELS": ""}).gemini_fallback_models == ()


def test_relative_sqlite_paths_are_resolved_from_the_repository_root():
    url = load_settings({"DATABASE_URL": "sqlite:///data/test.db"}).database_url
    assert url == f"sqlite:///{(REPO_ROOT / 'data' / 'test.db').as_posix()}"


def test_in_memory_and_other_database_urls_are_left_alone():
    assert load_settings({"DATABASE_URL": "sqlite:///:memory:"}).database_url == "sqlite:///:memory:"
    assert load_settings({"DATABASE_URL": "postgresql://u@h/db"}).database_url == "postgresql://u@h/db"


def test_numbers_are_parsed_and_validated():
    settings = load_settings({"CACHE_TTL_SECONDS": "60", "MAX_CONCURRENT_LLM_CALLS": "5"})
    assert (settings.cache_ttl_seconds, settings.max_concurrent_llm_calls) == (60, 5)
    with pytest.raises(ConfigError, match="CACHE_TTL_SECONDS"):
        load_settings({"CACHE_TTL_SECONDS": "soon"})
    with pytest.raises(ConfigError, match="MAX_CONCURRENT_LLM_CALLS"):
        load_settings({"MAX_CONCURRENT_LLM_CALLS": "0"})


def test_a_running_demo_is_paced_unless_switched_off():
    assert load_settings({}).demo_pace_ms == DEFAULT_DEMO_PACE_MS
    assert load_settings({"DEMO_PACE_MS": "0"}).demo_pace_ms == 0
    with pytest.raises(ConfigError, match="DEMO_PACE_MS"):
        load_settings({"DEMO_PACE_MS": "-5"})
