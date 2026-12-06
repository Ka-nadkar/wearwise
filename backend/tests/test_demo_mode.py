"""Demo mode end to end: the recorded sample products, replayed through the real agents.

These tests use the recordings in ``app/fixtures``, not fakes. They fail when a change to the agents
makes a recording unusable (a search query that is no longer the recorded one, for example), which
is the sign that the sample has to be recorded again with ``scripts/record_fixtures.py``.
"""
import json
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.config import APP_DIR, Settings
from app.core.pricing import Money, price_in_text
from app.core.text import is_grounded, quote_supported
from app.core.urls import url_key
from app.main import create_app

FIXTURES = APP_DIR / "fixtures"
RECORDINGS = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(FIXTURES.glob("*.json"))}
SLUGS = sorted(RECORDINGS)


@pytest.fixture
def demo(engine, tmp_path):
    """The real app in demo mode, on the real recordings."""
    settings = Settings(mode="demo", database_url="sqlite://", fixtures_dir=FIXTURES, static_dir=tmp_path / "no-ui")
    with TestClient(create_app(settings, engine=engine)) as client:
        yield client


def analyse(client, url, **body):
    response = client.post("/api/analyze", json={"url": url, **body})
    assert response.status_code == 200
    return [json.loads(line) for line in response.text.splitlines() if line]


def panels(stream):
    return {event["type"]: event for event in stream}


def recorded_text(recording, url):
    """Every text recorded for one link: the page Tavily read, or the search results that carried it."""
    key = url_key(url)
    texts = [page["text"] for page_url, page in recording["extract"].items() if page and url_key(page_url) == key]
    for hits in recording["search"].values():
        for hit in hits:
            if url_key(hit["url"]) == key:
                texts += [hit.get("raw_content") or "", hit.get("content") or ""]
    return "\n".join(texts)


def test_the_repository_ships_recordings_for_the_demo():
    assert len(SLUGS) >= 3
    assert len({recording["url"] for recording in RECORDINGS.values()}) == len(SLUGS)
    assert all(recording["label"] and recording["recorded_on"] for recording in RECORDINGS.values())


def test_the_samples_are_offered_as_examples(demo):
    body = demo.get("/api/config").json()
    assert body["mode"] == "demo"
    assert {sample["slug"] for sample in body["samples"]} == set(SLUGS)
    assert {sample["url"] for sample in body["samples"]} == {recording["url"] for recording in RECORDINGS.values()}


def examples(client):
    return {sample["slug"]: sample for sample in client.get("/api/config").json()["samples"]}


def test_an_example_tile_carries_the_verified_facts_of_its_product(demo):
    nike = examples(demo)["nike-air-force-1"]
    assert (nike["brand"], nike["title"], nike["retailer"]) == ("Nike", "Nike Air Force 1 '07", "nike.com")
    assert (nike["price"], nike["currency"]) == (119.99, "EUR")
    assert nike["image_url"].startswith("https://static.nike.com/")


def test_an_example_without_a_trustworthy_photo_has_none(demo):
    # every picture recorded for this page is the shop's menu banner, and a banner is not the product
    assert examples(demo)["patagonia-better-sweater"]["image_url"] is None


@pytest.mark.parametrize("slug", SLUGS)
def test_an_example_tile_shows_exactly_what_an_analysis_of_its_link_finds(demo, slug):
    tile = examples(demo)[slug]
    product = panels(analyse(demo, tile["url"]))["product"]["product"]
    for field in ("brand", "title", "retailer", "price", "currency", "image_url"):
        assert tile[field] == product[field], field


@pytest.mark.parametrize("slug", SLUGS)
def test_a_sample_replays_as_a_complete_analysis(demo, slug):
    stream = analyse(demo, RECORDINGS[slug]["url"])
    kinds = [event["type"] for event in stream]
    assert kinds[:2] == ["meta", "product"] and kinds[-1] == "done"
    assert sorted(kinds[2:-1]) == ["prices", "reviews", "specs"]
    shown = panels(stream)
    product = shown["product"]["product"]
    assert product["title"] and product["price_verified"] and product["price"] > 0
    for name in ("prices", "reviews", "specs"):
        assert shown[name]["panel"]["status"] in ("ok", "insufficient_data"), name  # a replay never fails


@pytest.mark.parametrize("slug", SLUGS)
def test_everything_shown_is_backed_by_the_recorded_pages(demo, slug):
    recording = RECORDINGS[slug]
    shown = panels(analyse(demo, recording["url"]))
    origin_text = recorded_text(recording, recording["url"])

    product = shown["product"]["product"]
    assert price_in_text(Money(Decimal(str(product["price"])), product["currency"]), origin_text)

    for offer in shown["prices"]["panel"]["offers"]:  # every offer's price is on that shop's own page
        text = recorded_text(recording, offer["url"])
        assert price_in_text(Money(Decimal(str(offer["price"])), offer["currency"]), text), offer["url"]

    reviews = shown["reviews"]["panel"]
    for point in reviews["pros"] + reviews["cons"]:  # every quote is on the page named as its source
        assert quote_supported(point["quote"], recorded_text(recording, point["source_url"])), point["quote"]

    specs = shown["specs"]["panel"]
    for item in specs["materials"] + specs["care"] + specs["features"]:
        assert is_grounded(item, origin_text), item


def test_each_sample_shows_what_it_was_chosen_to_show(demo):
    def prices_of(slug):
        return panels(analyse(demo, RECORDINGS[slug]["url"]))["prices"]["panel"]

    nike = prices_of("nike-air-force-1")
    assert nike["status"] == "ok" and nike["savings"] > 0 and nike["best_offer_url"]  # a cheaper shop exists

    birkenstock = prices_of("birkenstock-arizona")
    assert birkenstock["status"] == "ok" and birkenstock["offers"] and birkenstock["savings"] is None  # already the cheapest

    patagonia = prices_of("patagonia-better-sweater")
    assert patagonia["status"] == "insufficient_data" and patagonia["offers"] == [] and patagonia["message"]  # honest empty state


def test_a_link_that_was_never_recorded_gets_a_friendly_message(demo):
    stream = analyse(demo, "https://shop.example/never-recorded")
    assert [event["type"] for event in stream] == ["meta", "fatal"]
    assert "example products" in stream[1]["message"]
    assert "key" not in stream[1]["message"].lower()  # a shopper has no API keys to add


def test_rejecting_an_offer_in_demo_mode_recomputes_the_best_price(demo):
    url = RECORDINGS["nike-air-force-1"]["url"]
    before = panels(analyse(demo, url))["prices"]["panel"]
    best = next(offer for offer in before["offers"] if offer["url"] == before["best_offer_url"])

    outcome = demo.post("/api/rejections", json={"url": url, "offer_url": best["url"]})
    assert outcome.status_code == 200

    after = outcome.json()["prices"]
    assert best["url"] not in {offer["url"] for offer in after["offers"]}
    assert after["best_offer_url"] != best["url"]
    assert after["savings"] is None or after["savings"] < before["savings"]


def test_a_saved_sample_can_be_checked_again_in_demo_mode(demo):
    url = RECORDINGS["nike-air-force-1"]["url"]
    analyse(demo, url)
    saved = demo.post("/api/watchlist", json={"url": url})
    assert saved.status_code in (200, 201)
    item_id = saved.json()["id"]

    refreshed = demo.post(f"/api/watchlist/{item_id}/refresh")
    assert refreshed.status_code == 200
    body = refreshed.json()
    assert len(body["history"]) == 2
    assert body["origin_price"] == body["history"][-1]["origin"]
    assert body["best_price"] == body["history"][-1]["best"]
