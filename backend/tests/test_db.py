from datetime import datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import PricePoint, RejectedMatch, WatchItem, init_db, make_engine

NOW = datetime(2026, 12, 1, 9, 0)


def test_a_database_file_is_created_with_its_folder_and_foreign_keys_on(tmp_path):
    path = tmp_path / "nested" / "folder" / "wearwise.db"
    engine = make_engine(f"sqlite:///{path.as_posix()}")
    init_db(engine)
    init_db(engine)  # starting twice is harmless
    with engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
        tables = {row[0] for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
    engine.dispose()
    assert path.is_file()
    assert {"watch_items", "price_points", "rejected_matches"} <= tables


def test_a_price_point_cannot_point_at_a_product_that_does_not_exist(session):
    session.add(PricePoint(item_id=42, observed_at=NOW, currency="EUR", origin_minor=100))
    with pytest.raises(IntegrityError):
        session.commit()


def test_the_same_link_cannot_be_saved_twice(session):
    def item():
        return WatchItem(url="https://shop.example/p", retailer="shop.example", title="Shirt", snapshot="{}", saved_at=NOW, checked_at=NOW)

    session.add(item())
    session.commit()
    session.add(item())
    with pytest.raises(IntegrityError):
        session.commit()


def test_the_same_rejection_cannot_be_stored_twice(session):
    def rejection():
        return RejectedMatch(origin_url="https://a.example/p", offer_url="https://b.example/p", rejected_at=NOW)

    session.add(rejection())
    session.commit()
    session.add(rejection())
    with pytest.raises(IntegrityError):
        session.commit()
