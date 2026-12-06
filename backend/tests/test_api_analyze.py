"""Tests for POST /api/analyze: the NDJSON stream a browser reads."""
import json
import logging

from sqlalchemy.orm import Session

from app.orchestrator import FAILED
from app.repository import Watchlist
from tests.scenario import FOOTLOCKER, URL


def events(client, url=URL, **body):
    response = client.post("/api/analyze", json={"url": url, **body})
    assert response.status_code == 200
    return [json.loads(line) for line in response.text.splitlines() if line]


def types(stream):
    return [event["type"] for event in stream]


def test_an_analysis_is_streamed_as_one_json_object_per_line(client):
    response = client.post("/api/analyze", json={"url": URL})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/x-ndjson")
    assert response.headers["cache-control"] == "no-store"
    stream = [json.loads(line) for line in response.text.splitlines()]
    assert types(stream)[:2] == ["meta", "product"] and types(stream)[-1] == "done"
    assert sorted(types(stream)[2:-1]) == ["prices", "reviews", "specs"]


def test_the_stream_carries_the_verified_panels(client):
    stream = {event["type"]: event for event in events(client)}
    assert stream["meta"]["mode"] == "demo" and stream["meta"]["cached"] is False
    assert stream["product"]["product"]["sku"] == "CW2288-111"
    prices = stream["prices"]["panel"]
    assert prices["status"] == "ok" and prices["best_offer_url"] == FOOTLOCKER and prices["savings"] == 10.0
    assert stream["reviews"]["panel"]["label"] == "positive"
    assert stream["specs"]["panel"]["sizes"] == ["41", "42"]


def test_a_link_with_tracking_parameters_is_the_same_product_and_comes_from_the_cache(client, llm):
    first = events(client, URL + "?utm_source=newsletter#reviews")
    calls = len(llm.calls)
    second = events(client, URL)
    assert first[0]["url"] == URL and first[0]["cached"] is False
    assert second[0]["cached"] is True and len(llm.calls) == calls


def test_fresh_asks_the_services_again(client, llm):
    events(client)
    calls = len(llm.calls)
    assert events(client, fresh=True)[0]["cached"] is False
    assert len(llm.calls) == 2 * calls


def test_a_page_that_cannot_be_read_or_found_elsewhere_ends_the_stream_with_a_message(client, search):
    search.pages.clear()
    search.results.clear()
    stream = events(client)
    assert types(stream) == ["meta", "stage", "fatal"]
    assert stream[1]["stage"] == "identifying"
    assert "could not find it in other shops" in stream[2]["message"]


def test_a_link_that_is_not_a_link_is_refused_with_a_plain_sentence(client):
    for bad, message in (("", "Please paste a product link."), ("http://localhost/x", "not a local address")):
        response = client.post("/api/analyze", json={"url": bad})
        assert response.status_code == 422
        assert message in response.json()["detail"]


def test_a_missing_link_is_refused_in_the_same_shape(client):
    response = client.post("/api/analyze", json={})
    assert response.status_code == 422
    assert isinstance(response.json()["detail"], str)


def test_offers_the_user_rejected_are_left_out(client):
    with Session(client.app.state.engine) as session:
        Watchlist(session).reject(URL, FOOTLOCKER)
    prices = next(event["panel"] for event in events(client) if event["type"] == "prices")
    assert prices["status"] == "insufficient_data" and prices["offers"] == []


def test_an_unexpected_crash_is_reported_inside_the_stream_and_never_leaks(client, caplog):
    async def explode(*args, **kwargs):
        raise RuntimeError("secret internals")
        yield  # makes this an async generator

    client.app.state.service.analyze = explode
    with caplog.at_level(logging.ERROR):
        response = client.post("/api/analyze", json={"url": URL})
    assert [json.loads(line) for line in response.text.splitlines()] == [{"type": "fatal", "message": FAILED}]
    assert "secret internals" not in response.text
    assert "The analysis stream failed" in caplog.text
