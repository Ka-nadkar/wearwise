"""Tests for the rejection endpoints: wrong matches are hidden now, remembered, and can be restored."""
import json

from tests.scenario import FOOTLOCKER, URL


def analyse(client, **body):
    response = client.post("/api/analyze", json={"url": URL, **body})
    return {event["type"]: event for event in map(json.loads, response.text.splitlines())}


def reject(client, offer_url=FOOTLOCKER):
    return client.post("/api/rejections", json={"url": URL, "offer_url": offer_url})


def test_rejecting_an_offer_returns_the_prices_without_it(client):
    analyse(client)
    response = reject(client)
    body = response.json()
    assert response.status_code == 200 and body["rejected"] == 1
    assert body["prices"]["status"] == "insufficient_data"
    assert body["prices"]["offers"] == [] and body["prices"]["best_offer_url"] is None


def test_the_rejected_offer_stays_away_when_the_product_is_analysed_again(client):
    analyse(client)
    reject(client)
    again = analyse(client, fresh=True)
    assert again["prices"]["panel"]["offers"] == []


def test_a_link_with_tracking_parameters_is_the_same_offer(client):
    analyse(client)
    assert reject(client, FOOTLOCKER + "?utm_source=ads").json()["prices"]["offers"] == []


def test_rejecting_the_same_offer_twice_counts_once(client):
    analyse(client)
    assert reject(client).json()["rejected"] == 1
    assert reject(client).json()["rejected"] == 1


def test_without_a_known_analysis_the_answer_carries_no_prices(client):
    assert reject(client).json() == {"rejected": 1, "prices": None}


def test_a_bad_rejection_is_refused_with_a_plain_sentence(client):
    response = client.post("/api/rejections", json={"url": "", "offer_url": FOOTLOCKER})
    assert response.status_code == 422 and "Please paste a product link" in response.json()["detail"]
    assert client.post("/api/rejections", json={"url": URL}).status_code == 422


def test_restoring_brings_the_offers_back_on_the_next_analysis(client):
    reject(client)
    assert analyse(client)["prices"]["panel"]["offers"] == []  # computed without the offer, then remembered
    response = client.delete("/api/rejections", params={"url": URL})
    assert response.status_code == 200 and response.json() == {"restored": 1}
    assert client.app.state.service.cached(URL) is None  # the remembered answer lacked the offer
    again = analyse(client)
    assert again["meta"]["cached"] is False
    assert again["prices"]["panel"]["best_offer_url"] == FOOTLOCKER


def test_restoring_a_product_without_rejections_restores_nothing(client):
    assert client.delete("/api/rejections", params={"url": URL}).json() == {"restored": 0}


def test_restoring_needs_a_usable_link(client):
    response = client.delete("/api/rejections", params={"url": "http://localhost/x"})
    assert response.status_code == 422 and "not a local address" in response.json()["detail"]
    assert client.delete("/api/rejections").status_code == 422
