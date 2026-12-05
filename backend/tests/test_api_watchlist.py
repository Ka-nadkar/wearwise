"""Tests for the watchlist endpoints: save from the cache, list, detail, refresh, delete."""
import pytest

from app.api.watchlist import EXPIRED, NOT_FOUND
from app.clients.base import ExternalServiceError, RateLimited
from app.orchestrator import BUSY
from tests import scenario
from tests.fakes import page
from tests.scenario import FOOTLOCKER, PAGE_TEXT, URL

SECOND_URL = "https://www.nike.com/t/a-second-shoe"


def analyse(client, url=URL):
    assert client.post("/api/analyze", json={"url": url}).status_code == 200


def save(client, url=URL):
    return client.post("/api/watchlist", json={"url": url})


def saved_id(client, url=URL):
    analyse(client, url)
    return save(client, url).json()["id"]


def history(card):
    return [(point["origin"], point["best"]) for point in card["history"]]


def cheaper_at_the_pasted_shop(search, llm):
    """Change what the fakes serve, as if the pasted shop had cut its price to 99.99."""
    search.pages[URL] = page(URL, PAGE_TEXT.replace("€119.99", "€99.99"))
    llm.answers["resolve"] = llm.answers["resolve"].model_copy(update={"price_text": "€99.99"})


def test_the_watchlist_starts_empty(client):
    assert client.get("/api/watchlist").json() == []


def test_a_product_that_was_not_just_analysed_cannot_be_saved(client):
    response = save(client)
    assert response.status_code == 409 and response.json() == {"detail": EXPIRED}


def test_saving_stores_exactly_what_the_user_was_looking_at(client, llm):
    analyse(client)
    calls = len(llm.calls)
    response = save(client)
    card = response.json()
    assert response.status_code == 201 and len(llm.calls) == calls  # taken from the cache, no new calls
    assert (card["title"], card["brand"], card["retailer"], card["url"]) == ("Nike Air Force 1 '07 Men's Shoes", "Nike", "nike.com", URL)
    assert (card["origin_price"], card["best_price"], card["best_retailer"], card["currency"]) == (119.99, 109.99, "footlocker.example", "EUR")
    assert history(card) == [(119.99, 109.99)]


def test_saving_the_same_product_again_is_a_new_check_and_not_a_duplicate(client):
    first = saved_id(client)
    response = save(client)
    assert response.status_code == 200 and response.json()["id"] == first
    assert len(client.get("/api/watchlist").json()) == 1
    assert len(response.json()["history"]) == 2


def test_saved_products_are_listed_newest_first(client, search):
    search.pages[SECOND_URL] = page(SECOND_URL, PAGE_TEXT)
    older, newer = saved_id(client), saved_id(client, SECOND_URL)
    assert [card["id"] for card in client.get("/api/watchlist").json()] == [newer, older]


def test_one_product_comes_with_its_saved_analysis_and_history(client):
    item_id = saved_id(client)
    detail = client.get(f"/api/watchlist/{item_id}").json()
    assert detail["id"] == item_id and history(detail) == [(119.99, 109.99)]
    analysis = detail["analysis"]
    assert analysis["product"]["sku"] == "CW2288-111" and analysis["mode"] == "demo"
    assert analysis["prices"]["best_offer_url"] == FOOTLOCKER
    assert analysis["reviews"]["label"] == "positive" and analysis["specs"]["sizes"] == ["41", "42"]


def test_an_unknown_product_is_a_plain_404(client):
    for response in (client.get("/api/watchlist/999"), client.post("/api/watchlist/999/refresh"), client.delete("/api/watchlist/999")):
        assert response.status_code == 404 and response.json() == {"detail": NOT_FOUND}


def test_an_id_that_is_not_a_number_is_refused_in_the_same_shape(client):
    response = client.get("/api/watchlist/abc")
    assert response.status_code == 422 and isinstance(response.json()["detail"], str)


def test_deleting_removes_the_product(client):
    item_id = saved_id(client)
    assert client.delete(f"/api/watchlist/{item_id}").status_code == 204
    assert client.get(f"/api/watchlist/{item_id}").status_code == 404
    assert client.get("/api/watchlist").json() == []
    assert client.delete(f"/api/watchlist/{item_id}").status_code == 404


def test_refreshing_adds_a_point_to_the_history_and_updates_the_prices(client, search, llm):
    item_id = saved_id(client)
    cheaper_at_the_pasted_shop(search, llm)
    before = len(llm.calls)
    response = client.post(f"/api/watchlist/{item_id}/refresh")
    detail = response.json()
    assert response.status_code == 200
    assert history(detail) == [(119.99, 109.99), (99.99, 109.99)]
    assert (detail["origin_price"], detail["best_price"]) == (99.99, 109.99)
    assert detail["analysis"]["product"]["price"] == 99.99
    assert llm.tasks()[before:] == ["resolve", "prices"]  # reviews and specs were not run again
    assert detail["analysis"]["reviews"]["label"] == "positive"  # kept as saved


def test_a_refresh_that_cannot_read_the_page_changes_nothing(client, search):
    item_id = saved_id(client)
    search.pages.clear()
    response = client.post(f"/api/watchlist/{item_id}/refresh")
    assert response.status_code == 422 and "could not read that page" in response.json()["detail"]
    assert len(client.get(f"/api/watchlist/{item_id}").json()["history"]) == 1


@pytest.mark.parametrize(
    ("error", "status", "message"),
    [
        (RateLimited("tavily", "HTTP 429 quota"), 429, BUSY),
        (ExternalServiceError("tavily", "The page reader is down."), 502, "The page reader is down."),
    ],
)
def test_a_service_failure_during_a_refresh_is_explained_and_changes_nothing(client, search, error, status, message):
    item_id = saved_id(client)
    search.extract_error = error
    response = client.post(f"/api/watchlist/{item_id}/refresh")
    assert (response.status_code, response.json()) == (status, {"detail": message})
    assert len(client.get(f"/api/watchlist/{item_id}").json()["history"]) == 1


def test_an_offer_rejected_before_saving_is_not_saved(client):
    analyse(client)
    client.post("/api/rejections", json={"url": URL, "offer_url": FOOTLOCKER})
    card = save(client).json()
    assert card["best_price"] is None
    assert client.get(f"/api/watchlist/{card['id']}").json()["analysis"]["prices"]["offers"] == []


def test_an_offer_rejected_after_saving_disappears_from_the_detail_view(client):
    item_id = saved_id(client)
    client.post("/api/rejections", json={"url": URL, "offer_url": FOOTLOCKER})
    prices = client.get(f"/api/watchlist/{item_id}").json()["analysis"]["prices"]
    assert prices["status"] == "insufficient_data" and prices["offers"] == []


def test_a_refresh_keeps_rejected_offers_out(client):
    item_id = saved_id(client)
    client.post("/api/rejections", json={"url": URL, "offer_url": FOOTLOCKER})
    detail = client.post(f"/api/watchlist/{item_id}/refresh").json()
    assert detail["best_price"] is None and detail["analysis"]["prices"]["offers"] == []


def test_rejecting_an_offer_of_a_saved_product_corrects_its_card_without_a_new_check(client):
    saved_id(client)
    before = client.get("/api/watchlist").json()[0]
    assert before["best_price"] == 109.99
    client.post("/api/rejections", json={"url": URL, "offer_url": FOOTLOCKER})
    card = client.get("/api/watchlist").json()[0]
    assert (card["best_price"], card["best_retailer"], card["origin_price"]) == (None, None, 119.99)
    assert history(card) == [(119.99, None)]
    assert card["checked_at"] == before["checked_at"]


def test_the_answer_to_a_rejection_comes_from_the_saved_analysis_when_the_cache_is_gone(client):
    saved_id(client)
    client.app.state.service.forget(URL)
    body = client.post("/api/rejections", json={"url": URL, "offer_url": FOOTLOCKER}).json()
    assert body["rejected"] == 1
    assert body["prices"]["status"] == "insufficient_data" and body["prices"]["offers"] == []
