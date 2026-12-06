"""Tests for price parsing and for the check that a price really appears on the page."""
from decimal import Decimal

import pytest

from app.core.pricing import Money, find_prices, parse_price, price_in_text


@pytest.mark.parametrize(
    "text, amount, currency",
    [
        ("€59.99", "59.99", "EUR"),
        ("59,99 €", "59.99", "EUR"),
        ("£1,299.00", "1299.00", "GBP"),
        ("1.299,00 €", "1299.00", "EUR"),
        ("1 299,00 €", "1299.00", "EUR"),
        ("$ 49", "49", "USD"),
        ("EUR 49.90", "49.90", "EUR"),
        ("49.90 EUR", "49.90", "EUR"),
        ("CA$ 80", "80", "CAD"),
        ("from 20 GBP", "20", "GBP"),
        ("Now only 34,95€ incl. VAT", "34.95", "EUR"),
        ("€1.299", "1299", "EUR"),
    ],
)
def test_parse_price_reads_common_formats(text, amount, currency):
    assert parse_price(text) == Money(Decimal(amount), currency)


@pytest.mark.parametrize("text", [None, "", "free shipping", "59.99", "size 42", "0 €", "€0.00"])
def test_parse_price_returns_none_when_there_is_no_price(text):
    assert parse_price(text) is None


def test_find_prices_returns_every_price_in_order():
    prices = find_prices("Was €79.99, now €59.99. Delivery from £4.50.")
    assert prices == [
        Money(Decimal("79.99"), "EUR"),
        Money(Decimal("59.99"), "EUR"),
        Money(Decimal("4.50"), "GBP"),
    ]


def test_price_in_text_accepts_a_price_shown_on_the_page():
    assert price_in_text(Money(Decimal("59.99"), "EUR"), "Jetzt nur 59,99 € inkl. MwSt.")


def test_price_in_text_rejects_an_invented_price():
    assert not price_in_text(Money(Decimal("49.99"), "EUR"), "Jetzt nur 59,99 € inkl. MwSt.")


def test_price_in_text_requires_the_same_currency():
    assert not price_in_text(Money(Decimal("59.99"), "USD"), "Now €59.99")


def test_money_minor_units_round_half_up():
    assert Money(Decimal("59.99"), "EUR").minor == 5999
    assert Money(Decimal("10.005"), "EUR").minor == 1001


def test_money_matches_ignores_sub_cent_differences():
    assert Money(Decimal("10.00"), "EUR").matches(Money(Decimal("10.004"), "EUR"))
    assert not Money(Decimal("10.00"), "EUR").matches(Money(Decimal("10.01"), "EUR"))


def test_a_style_code_at_the_end_of_a_line_is_not_read_as_a_price():
    text = "Article number: B75806\n€110.00\nFree delivery over €50"
    assert find_prices(text) == [Money(Decimal("110.00"), "EUR"), Money(Decimal("50"), "EUR")]
