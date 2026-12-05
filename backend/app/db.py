"""Database setup: one SQLite file, created on first start.

Three tables hold everything the app remembers:

* ``watch_items``: products the user saved, with the last full analysis as a JSON snapshot;
* ``price_points``: one row per price check, so the history chart has something to draw;
* ``rejected_matches``: offers the user said are not the same product, so they never come back.

Prices are stored as integers in minor units (cents), never as floats, so history never drifts.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.pool import StaticPool

_SQLITE_PREFIX = "sqlite:///"


class Base(DeclarativeBase):
    pass


class WatchItem(Base):
    """A product on the watchlist."""

    __tablename__ = "watch_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(String(2048), unique=True)  # the normalised link that was analysed
    retailer: Mapped[str] = mapped_column(String(255))
    title: Mapped[str] = mapped_column(String(255))
    brand: Mapped[str | None] = mapped_column(String(120))
    image_url: Mapped[str | None] = mapped_column(String(1000))
    snapshot: Mapped[str] = mapped_column(Text)  # the last AnalysisResult as JSON
    saved_at: Mapped[datetime] = mapped_column(DateTime)  # UTC
    checked_at: Mapped[datetime] = mapped_column(DateTime)  # UTC, the last price check

    prices: Mapped[list[PricePoint]] = relationship(
        back_populates="item", cascade="all, delete-orphan", order_by="PricePoint.observed_at, PricePoint.id"
    )


class PricePoint(Base):
    """The prices seen at one check: at the shop the user pasted, and the best confirmed offer elsewhere."""

    __tablename__ = "price_points"

    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("watch_items.id", ondelete="CASCADE"), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime)  # UTC
    currency: Mapped[str | None] = mapped_column(String(3))
    origin_minor: Mapped[int | None]  # price at the pasted shop, in cents
    best_minor: Mapped[int | None]  # cheapest confirmed offer elsewhere, in cents
    best_retailer: Mapped[str | None] = mapped_column(String(255))

    item: Mapped[WatchItem] = relationship(back_populates="prices")


class RejectedMatch(Base):
    """An offer the user said is not the same product. Remembered per product, not per watchlist entry."""

    __tablename__ = "rejected_matches"
    __table_args__ = (UniqueConstraint("origin_url", "offer_url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    origin_url: Mapped[str] = mapped_column(String(2048), index=True)  # normalised
    offer_url: Mapped[str] = mapped_column(String(2048))  # normalised
    rejected_at: Mapped[datetime] = mapped_column(DateTime)  # UTC


def make_engine(url: str) -> Engine:
    """Create the engine. For a SQLite file the folder is created, and foreign keys are switched on."""
    options: dict = {}
    sqlite = url.startswith("sqlite")
    if sqlite:
        options["connect_args"] = {"check_same_thread": False}  # FastAPI serves requests from several threads
        if url in ("sqlite://", f"{_SQLITE_PREFIX}:memory:"):
            options["poolclass"] = StaticPool  # an in-memory database lives in one connection only
        elif url.startswith(_SQLITE_PREFIX):
            Path(url[len(_SQLITE_PREFIX):]).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, **options)
    if sqlite:

        @event.listens_for(engine, "connect")
        def _enforce_foreign_keys(connection, _record):  # SQLite ignores them unless asked
            connection.execute("PRAGMA foreign_keys=ON")

    return engine


def init_db(engine: Engine) -> None:
    """Create the tables that do not exist yet. Safe to call on every start."""
    Base.metadata.create_all(engine)
