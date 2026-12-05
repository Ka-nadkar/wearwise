"""Shared test fixtures."""
import pytest
from sqlalchemy.orm import Session

from app.db import init_db, make_engine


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
