"""Tests for the API shapes and for the shapes sent to Gemini."""
import pytest
from pydantic import ValidationError

from app.llm_schemas import OfferProposals, ProductExtraction, ReviewExtraction, SpecExtraction
from app.schemas import AnalyzeRequest, Offer, PricesPanel, ProductCore, RejectRequest, SaveRequest


def test_analyze_request_normalises_the_link():
    request = AnalyzeRequest(url="Example.com/p/1?utm_source=news")
    assert request.url == "https://example.com/p/1"
    assert request.fresh is False


def test_analyze_request_rejects_a_local_address_with_a_readable_message():
    with pytest.raises(ValidationError, match="public link"):
        AnalyzeRequest(url="http://localhost:8000/x")


def test_product_core_needs_only_url_retailer_and_title():
    product = ProductCore(url="https://e.com/p", retailer="e.com", title="Linen shirt")
    assert product.price is None
    assert product.price_verified is False


def test_panels_only_accept_known_statuses():
    with pytest.raises(ValidationError):
        PricesPanel(status="maybe")


def test_offers_only_accept_known_levels():
    with pytest.raises(ValidationError):
        Offer(url="u", retailer="r", title="t", price=1.0, currency="EUR", confidence=0.9, level="rejected")


def _contains_key(node, key: str) -> bool:
    if isinstance(node, dict):
        return key in node or any(_contains_key(value, key) for value in node.values())
    if isinstance(node, list):
        return any(_contains_key(item, key) for item in node)
    return False


@pytest.mark.parametrize("schema", [ProductExtraction, OfferProposals, ReviewExtraction, SpecExtraction])
def test_llm_schemas_have_no_defaults_because_gemini_rejects_them(schema):
    assert not _contains_key(schema.model_json_schema(), "default")


def test_a_save_request_normalises_its_link_and_refuses_a_bad_one():
    assert SaveRequest(url="Shop.example/p?utm_source=x").url == "https://shop.example/p"
    with pytest.raises(ValueError, match="Please paste a product link"):
        SaveRequest(url="  ")


def test_a_reject_request_normalises_the_product_but_never_refuses_the_offer_link():
    request = RejectRequest(url="Shop.example/p", offer_url="https://other.example/x?utm_source=ad")
    assert (request.url, request.offer_url) == ("https://shop.example/p", "https://other.example/x")
    assert RejectRequest(url="shop.example/p", offer_url="not a link").offer_url == "not a link"
