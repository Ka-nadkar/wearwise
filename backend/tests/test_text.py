"""Tests for the text helpers that decide whether a claim is supported by its source."""
import pytest

from app.core.text import alnum, clean_page_text, fold, is_grounded, markdown_image_urls, quote_supported, tokens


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


# --- clean_page_text ------------------------------------------------------------------------


def test_images_are_dropped_and_links_keep_only_their_label():
    markdown = "![Samba OG Shoes](https://assets.example/a/b/c_01.jpg) [Men's Shoes](https://shop.example/men) now €99.99"
    assert clean_page_text(markdown) == "Men's Shoes now €99.99"


def test_a_picture_that_is_also_a_link_leaves_nothing_behind():
    assert clean_page_text("[![Logo](https://x.example/l.png)](https://x.example/)\nSamba OG") == "Samba OG"


def test_lines_with_only_markup_vanish_and_blank_runs_become_one_blank_line():
    markdown = "# Samba OG\n\n\n\n* \n---\n|  |\n\nStyle: B75806\n\n\n"
    assert clean_page_text(markdown) == "# Samba OG\n\nStyle: B75806"


def test_spacing_inside_a_line_is_tidied_but_prices_and_codes_survive():
    assert clean_page_text("  Price:  € 119,99 \t Style  CW2288-111  ") == "Price: € 119,99 Style CW2288-111"


@pytest.mark.parametrize("empty", [None, "", "   \n \n", "![only](https://x.example/i.png)"])
def test_nothing_in_means_nothing_out(empty):
    assert clean_page_text(empty) == ""


# --- markdown_image_urls --------------------------------------------------------------------


def test_picture_addresses_come_out_in_page_order_without_repeats():
    markdown = (
        "![Samba](https://a.example/1.jpg)\n[![Logo](https://a.example/logo.png)](https://a.example/)\n"
        '![Samba again](https://a.example/1.jpg "title") text ![](https://a.example/2.webp)'
    )
    assert markdown_image_urls(markdown, limit=10) == [
        "https://a.example/1.jpg",
        "https://a.example/logo.png",
        "https://a.example/2.webp",
    ]


def test_only_web_addresses_count_and_ordinary_links_are_not_pictures():
    markdown = "![inline](data:image/png;base64,AAAA) ![local](/img/x.jpg) [a link](https://a.example/page) ![ok](https://a.example/ok.jpg)"
    assert markdown_image_urls(markdown, limit=10) == ["https://a.example/ok.jpg"]


def test_the_list_is_cut_at_the_limit():
    markdown = "\n".join(f"![p](https://a.example/{n}.jpg)" for n in range(30))
    assert markdown_image_urls(markdown, limit=5) == [f"https://a.example/{n}.jpg" for n in range(5)]


@pytest.mark.parametrize("empty", [None, "", "no pictures here"])
def test_no_markdown_pictures_means_an_empty_list(empty):
    assert markdown_image_urls(empty, limit=10) == []
