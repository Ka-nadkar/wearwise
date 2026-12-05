"""Tests for the text helpers that decide whether a claim is supported by its source."""
import pytest

from app.core.text import alnum, fold, is_grounded, quote_supported, tokens


def test_fold_strips_accents_case_and_extra_whitespace():
    assert fold("  Café   ZÜRICH Jacket ") == "cafe zurich jacket"


def test_fold_handles_empty_values():
    assert fold(None) == ""
    assert fold("") == ""


def test_tokens_keep_names_and_numbers_but_drop_stopwords_and_single_letters():
    assert tokens("Levi's 501® Original Fit Jeans") == {"levi", "501", "original", "fit", "jeans"}


def test_tokens_keep_single_digits():
    assert "1" in tokens("Nike Air Force 1")


def test_tokens_can_keep_stopwords():
    assert "the" in tokens("the north face", keep_stopwords=True)
    assert "the" not in tokens("the north face")


def test_alnum_makes_style_codes_comparable():
    assert alnum("CW2288-111") == alnum("cw2288 111") == "cw2288111"


@pytest.mark.parametrize(
    "claim, source, expected",
    [
        ("100% cotton", "Material: 100% Cotton. Machine wash.", True),  # verbatim, other case
        ("98% cotton, 2% elastane", "98% cotton 2% elastane", True),  # punctuation differs
        ("Machine wash cold", "Wash machine cold at 30 degrees", True),  # same words, other order
        ("100% wool", "Material: 100% cotton", False),  # a key word is missing
        ("95% cotton", "Material: 100% cotton", False),  # a number differs
        ("", "anything", False),
        ("Dry clean only", "", False),
    ],
)
def test_is_grounded(claim, source, expected):
    assert is_grounded(claim, source) is expected


REVIEW = "I bought these in a size up because they run small. The leather feels sturdy, but the laces fray quickly!"


def test_quote_supported_ignores_case_and_punctuation():
    assert quote_supported("the leather feels sturdy but the laces fray quickly", REVIEW)


def test_quote_supported_accepts_a_slightly_altered_long_quote():
    assert quote_supported("I bought these in a size up because they run small really", REVIEW)


def test_quote_supported_rejects_a_made_up_quote():
    assert not quote_supported("Customers love the extremely comfortable memory foam sole", REVIEW)


def test_quote_supported_rejects_words_scattered_across_the_text():
    assert not quote_supported("laces run small sturdy because bought", REVIEW)


def test_quote_supported_rejects_very_short_inexact_quotes():
    assert not quote_supported("run big", REVIEW)


def test_quote_supported_rejects_empty_quotes():
    assert not quote_supported("  ", REVIEW)
