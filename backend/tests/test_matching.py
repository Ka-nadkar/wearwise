"""Tests for offer matching: the confidence score that decides which offers the user sees."""
from decimal import Decimal

from app.core.matching import CandidateFacts, OriginFacts, score_candidate
from app.core.pricing import Money


def eur(value: str) -> Money:
    return Money(Decimal(value), "EUR")


ORIGIN = OriginFacts(
    title="Nike Air Force 1 '07 Men's Shoes",
    brand="Nike",
    color="White",
    sku="CW2288-111",
    price=eur("119.99"),
)


def candidate(title: str, text: str = "", price: str = "109.99", same: bool = True) -> CandidateFacts:
    return CandidateFacts(
        url="https://other-shop.example/p/1",
        title=title,
        text=text,
        price=eur(price),
        llm_same_product=same,
    )


def test_a_shared_style_code_confirms_the_match():
    result = score_candidate(ORIGIN, candidate("Air Force 1 07 sneakers", "Style: CW2288-111, white leather"))
    assert result.level == "confirmed"
    assert result.score >= 0.85
    assert "Same style code (CW2288-111)" in result.reasons


def test_same_name_brand_and_colour_confirm_without_a_style_code():
    result = score_candidate(ORIGIN, candidate("Nike Air Force 1 '07 Men's Shoes - White", "Free returns"))
    assert result.level == "confirmed"
    assert result.components["sku"] == 0.0


def test_another_model_of_the_same_brand_is_rejected():
    result = score_candidate(ORIGIN, candidate("Nike Air Max 90 Men's Shoes", "Colour: White", same=False))
    assert result.level == "rejected"


def test_the_ai_hint_alone_cannot_confirm_an_offer():
    result = score_candidate(ORIGIN, candidate("Completely different leather boots", "Colour: black", same=True))
    assert result.level == "rejected"
    assert result.score < 0.3


def test_a_suspiciously_cheap_price_downgrades_a_match_to_possible():
    result = score_candidate(ORIGIN, candidate("Nike Air Force 1 '07 Men's Shoes - White", price="9.99"))
    assert result.level == "possible"
    assert "Price is far from the original: check carefully" in result.reasons


def test_a_different_colour_downgrades_a_match_and_says_so():
    result = score_candidate(ORIGIN, candidate("Nike Air Force 1 '07 Men's Shoes - Black", "Colour: Black"))
    assert result.level == "possible"
    assert "A different colour is mentioned" in result.reasons


def test_a_missing_brand_on_the_page_is_reported():
    result = score_candidate(ORIGIN, candidate("Air Force 1 '07 Men's Shoes - White", "Free returns"))
    assert result.components["brand"] == 0.0
    assert "Brand not found on the page" in result.reasons


def test_unknown_facts_are_left_out_instead_of_counting_against_the_offer():
    origin = OriginFacts(title="Linen shirt", brand=None, color=None, sku=None, price=None)
    result = score_candidate(origin, candidate("Linen shirt"))
    assert result.components["brand"] is None
    assert result.components["color"] is None
    assert result.components["sku"] is None
    assert result.components["price"] is None
    assert result.level == "confirmed"


def test_short_style_codes_are_ignored_because_they_match_by_chance():
    origin = OriginFacts(title="Levi's 501 Jeans", brand="Levi's", color=None, sku="501", price=None)
    result = score_candidate(origin, candidate("Levi's 501 Jeans"))
    assert result.components["sku"] is None


def test_prices_in_another_currency_are_not_compared():
    gbp = CandidateFacts(
        url="https://other-shop.example/p/1",
        title="Nike Air Force 1 '07 Men's Shoes - White",
        text="",
        price=Money(Decimal("99.99"), "GBP"),
        llm_same_product=True,
    )
    assert score_candidate(ORIGIN, gbp).components["price"] is None
