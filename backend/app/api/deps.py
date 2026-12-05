"""Dependencies the routes share."""
from __future__ import annotations

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.orm import Session

from app.repository import Watchlist
from app.service import AnalysisService


def get_service(request: Request) -> AnalysisService:
    return request.app.state.service


def get_watchlist(request: Request) -> Iterator[Watchlist]:
    """The watchlist on a database session of its own, closed when the request ends."""
    with Session(request.app.state.engine) as session:
        yield Watchlist(session)
