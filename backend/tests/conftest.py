"""Shared test fixtures."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import init_db, make_engine
from app.main import create_app
from tests import scenario


@pytest.fixture
def engine():
    """A fresh in-memory database for one test."""
    engine = make_engine("sqlite://")
    init_db(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def session(engine):
    with Session(engine) as session:
        yield session


# --- the web app, built with fakes ---------------------------------------------------------


@pytest.fixture
def search():
    return scenario.make_search()


@pytest.fixture
def llm():
    return scenario.make_llm()


@pytest.fixture
def make_app(engine, tmp_path):
    """Build the app on the test database. Keyword arguments replace parts of the default setup."""

    def build(*, search=None, llm=None, fixtures_dir=None, static_dir=None, **settings):
        config = Settings(
            mode="demo",
            database_url="sqlite://",
            static_dir=static_dir or tmp_path / "no-ui",
            fixtures_dir=fixtures_dir or tmp_path / "no-recordings",
            **settings,
        )
        return create_app(
            config, search=search or scenario.make_search(), llm=llm or scenario.make_llm(), engine=engine
        )

    return build


@pytest.fixture
def client(make_app, search, llm):
    """A test client for the app. The ``search`` and ``llm`` fixtures are the fakes it talks to."""
    with TestClient(make_app(search=search, llm=llm)) as client:
        yield client
