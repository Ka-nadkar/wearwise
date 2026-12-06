"""The web application: wires the clients, the database and the routes together.

Start it with ``uvicorn app.main:create_app --factory``. The factory form means that importing this
module reads no keys and creates no database; only starting the app does.
"""
from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.engine import Engine

from app.api import analysis, rejections, system, watchlist
from app.clients.base import LLMClient, SearchClient
from app.clients.factory import build_clients
from app.clients.recorded import Fixtures
from app.config import Settings, load_settings
from app.db import init_db, make_engine
from app.service import AnalysisService

DESCRIPTION = (
    "Paste a fashion product link. Wearwise shows where else it is sold and for how much, what "
    "buyers say about it, and what it is made of. An AI proposes every answer and plain code "
    "verifies it against the pages it came from."
)


def create_app(
    settings: Settings | None = None,
    *,
    search: SearchClient | None = None,
    llm: LLMClient | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    """Build the application.

    Tests pass fakes and an in-memory engine. Starting the real app passes nothing, and everything
    is built from the environment.
    """
    settings = settings or load_settings()
    fixtures = Fixtures(settings.fixtures_dir)
    if search is None or llm is None:
        default_search, default_llm = build_clients(settings, fixtures)
        search, llm = search or default_search, llm or default_llm
    owns_engine = engine is None
    engine = engine or make_engine(settings.database_url)
    init_db(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        if owns_engine:
            engine.dispose()

    app = FastAPI(
        title="Wearwise",
        version="1.0.0",
        description=DESCRIPTION,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.fixtures = fixtures
    app.state.samples = [system.sample_link(fixtures, sample) for sample in fixtures.samples]  # verified once, not per request
    app.state.engine = engine
    app.state.service = AnalysisService(search, llm, mode=settings.mode, ttl_seconds=settings.cache_ttl_seconds)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_request: Request, error: RequestValidationError) -> JSONResponse:
        """Answer every invalid request with one plain sentence in ``detail``, like the other errors."""
        problems = error.errors()
        message = str(problems[0]["msg"]).removeprefix("Value error, ") if problems else "The request is not valid."
        return JSONResponse(status_code=422, content={"detail": message})

    app.include_router(system.router)
    app.include_router(analysis.router)
    app.include_router(rejections.router)
    app.include_router(watchlist.router)

    if (settings.static_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="ui")  # last, so /api wins
    else:

        @app.get("/", include_in_schema=False)
        def ui_not_built() -> dict[str, str]:
            return {"app": "Wearwise API", "docs": "/api/docs", "note": "The web interface has not been built."}

    return app
