"""Runtime configuration, read from environment variables and an optional local ``.env`` file.

Two modes exist:

* ``live``: Tavily and Gemini are called with the keys from the environment.
* ``demo``: recorded responses are replayed through the same code, so the app runs with no keys
  and no network access. This is what assessors get by default.
"""
from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

APP_DIR = Path(__file__).resolve().parent
REPO_ROOT = APP_DIR.parent.parent

# Chosen by timing one structured answer per model on the same key: gemini-3.5-flash-lite 1.7 s,
# 3.6-flash 3.5 s, 3.5-flash 5.4 s, but 3.8-flash 30 s and 3.7-flash 62 s (with 504s on long pages).
# A pasted link fans out into four model calls, so the slow models made one analysis take minutes.
DEFAULT_MODEL = "gemini-3.6-flash"
DEFAULT_FALLBACK_MODELS = ("gemini-3.5-flash", "gemini-3.5-flash-lite")
# A demo replays recordings, which would answer at once. Pacing them makes a demo analysis take
# about four seconds, so the search can be seen as a shopper would see it. DEMO_PACE_MS=0 turns it off.
DEFAULT_DEMO_PACE_MS = 900
_SQLITE_PREFIX = "sqlite:///"


class ConfigError(RuntimeError):
    """The environment is set up in a way the app cannot work with. The message says how to fix it."""


@dataclass(frozen=True)
class Settings:
    mode: str  # "live" or "demo", already resolved
    tavily_api_key: str = ""
    gemini_api_key: str = ""
    gemini_model: str = DEFAULT_MODEL
    gemini_fallback_models: tuple[str, ...] = DEFAULT_FALLBACK_MODELS
    database_url: str = f"{_SQLITE_PREFIX}{(REPO_ROOT / 'data' / 'wearwise.db').as_posix()}"
    cache_ttl_seconds: int = 900
    max_concurrent_llm_calls: int = 3
    demo_pace_ms: int = 0  # the unit of the demo's pace; load_settings gives a running app DEFAULT_DEMO_PACE_MS
    static_dir: Path = APP_DIR / "static"
    fixtures_dir: Path = APP_DIR / "fixtures"


def _absolute_sqlite_url(url: str) -> str:
    """Resolve a relative SQLite path against the repository root, so the working directory never matters."""
    if not url.startswith(_SQLITE_PREFIX):
        return url
    path = url[len(_SQLITE_PREFIX):]
    if path in ("", ":memory:") or Path(path).is_absolute():
        return url
    return _SQLITE_PREFIX + (REPO_ROOT / path).as_posix()


def _integer(env: Mapping[str, str], name: str, default: int, minimum: int = 1) -> int:
    raw = env.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name} must be a whole number, got {raw!r}.") from None
    if value < minimum:
        raise ConfigError(f"{name} must be at least {minimum}, got {value}.")
    return value


def load_settings(environ: Mapping[str, str] | None = None) -> Settings:
    """Build the settings.

    With no argument the real environment is used, after loading ``.env`` from the repository
    root (variables that are already set win over the file). Tests pass a plain dict instead, so
    they never read the developer's real keys.
    """
    if environ is None:
        load_dotenv(REPO_ROOT / ".env", override=False)
        environ = os.environ
    env = environ

    tavily_key = env.get("TAVILY_API_KEY", "").strip()
    gemini_key = env.get("GEMINI_API_KEY", "").strip()
    requested = (env.get("WEARWISE_MODE", "auto").strip().lower()) or "auto"
    if requested not in ("auto", "live", "demo"):
        raise ConfigError(f"WEARWISE_MODE must be auto, live or demo, got {requested!r}.")
    have_keys = bool(tavily_key and gemini_key)
    if requested == "live" and not have_keys:
        raise ConfigError(
            "WEARWISE_MODE=live needs both TAVILY_API_KEY and GEMINI_API_KEY. "
            "Add them to .env, or set WEARWISE_MODE=demo."
        )
    mode = "live" if requested == "live" or (requested == "auto" and have_keys) else "demo"

    fallbacks_raw = env.get("GEMINI_FALLBACK_MODELS")
    fallbacks = (
        DEFAULT_FALLBACK_MODELS
        if fallbacks_raw is None
        else tuple(name.strip() for name in fallbacks_raw.split(",") if name.strip())
    )
    defaults = Settings(mode=mode)
    return Settings(
        mode=mode,
        tavily_api_key=tavily_key,
        gemini_api_key=gemini_key,
        gemini_model=env.get("GEMINI_MODEL", "").strip() or DEFAULT_MODEL,
        gemini_fallback_models=fallbacks,
        database_url=_absolute_sqlite_url(env.get("DATABASE_URL", "").strip() or defaults.database_url),
        cache_ttl_seconds=_integer(env, "CACHE_TTL_SECONDS", defaults.cache_ttl_seconds, minimum=0),
        max_concurrent_llm_calls=_integer(env, "MAX_CONCURRENT_LLM_CALLS", defaults.max_concurrent_llm_calls),
        demo_pace_ms=_integer(env, "DEMO_PACE_MS", DEFAULT_DEMO_PACE_MS, minimum=0),
    )
