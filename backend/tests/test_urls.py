"""Tests for the checks applied to the product link a user pastes."""
import pytest

from app.core.urls import LinkClues, hostname, is_private_host, link_clues, normalize_url, registered_domain, url_key


def test_normalize_url_drops_tracking_parameters_and_the_fragment():
    url = "https://WWW.Example.com/p/jacket?utm_source=x&color=blue&fbclid=abc#reviews"
    assert normalize_url(url) == "https://www.example.com/p/jacket?color=blue"


def test_normalize_url_adds_https_when_the_scheme_is_missing():
    assert normalize_url("example.com/p/1") == "https://example.com/p/1"


def test_normalize_url_sorts_parameters_so_equal_links_match():
    assert normalize_url("https://e.com/p?b=2&a=1") == normalize_url("https://e.com/p?a=1&b=2")


def test_normalize_url_keeps_a_non_default_port():
    assert normalize_url("http://shop.example.com:8080/x") == "http://shop.example.com:8080/x"


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "   ",
        "ftp://example.com/a",
        "javascript:alert(1)",
        "mailto:a@b.com",
        "https://",
        "http://localhost:8000/x",
        "http://127.0.0.1/x",
        "http://192.168.1.5/admin",
        "http://[::1]/x",
        "http://intranet/p",
    ],
)
def test_normalize_url_rejects_unusable_links(bad):
    with pytest.raises(ValueError):
        normalize_url(bad)


def test_normalize_url_rejects_overlong_links():
    with pytest.raises(ValueError):
        normalize_url("https://example.com/" + "a" * 3000)


def test_hostname_strips_www_and_lowercases():
    assert hostname("https://www.Zara.com/es/p") == "zara.com"


@pytest.mark.parametrize(
    "host, expected",
    [
        ("shop.example.com", "example.com"),
        ("www.example.co.uk", "example.co.uk"),
        ("example.com", "example.com"),
        ("a.b.example.com.au", "example.com.au"),
    ],
)
def test_registered_domain(host, expected):
    assert registered_domain(host) == expected


@pytest.mark.parametrize(
    "host, private",
    [("localhost", True), ("10.0.0.1", True), ("printer.local", True), ("8.8.8.8", False), ("zara.com", False)],
)
def test_is_private_host(host, private):
    assert is_private_host(host) is private


def test_url_key_sees_links_that_differ_only_in_tracking_and_case_as_the_same_page():
    assert url_key("https://Shop.example/p?utm_source=ad#top") == url_key("shop.example/p")


def test_url_key_never_raises_and_hands_back_text_that_is_not_a_link():
    assert url_key("not a link at all") == "not a link at all"
    assert url_key("") == ""


@pytest.mark.parametrize(
    ("url", "site", "words", "codes"),
    [
        ("https://www.adidas.com/us/samba-og-shoes/B75806.html", "adidas", ("samba", "og", "shoes"), ("B75806",)),
        (
            "https://www.converse.com/shop/p/chuck-70-unisex-high-top-shoe/162050MP.html",
            "converse",
            ("chuck", "70", "unisex", "high", "top", "shoe"),
            ("162050MP",),
        ),
        (
            "https://www.levi.com/US/en_US/clothing/men/jeans/straight/501-original-fit-mens-jeans/p/005010114",
            "levi",
            ("501", "original", "fit", "mens", "jeans"),
            ("005010114",),
        ),
        (
            "https://www.nike.com/fi/t/air-force-1-07-shoes-E5NnNyBr/CW2288-111",
            "nike",
            ("air", "force", "1", "07", "shoes"),
            ("CW2288-111",),
        ),
        (
            "https://en.zalando.de/levis-501-original-fit-jeans-straight-leg-stonewash-le222n0ik-k11.html",
            "zalando",
            ("levis", "501", "original", "fit", "jeans", "straight", "leg", "stonewash"),
            ("le222n0ik",),
        ),
        ("https://www2.hm.com/en_gb/productpage.1234567001.html", "hm", (), ("1234567001",)),
        ("https://shop.example.co.uk/products/classic-leather-sneaker", "example", ("classic", "leather", "sneaker"), ()),
        ("https://shop.example/view?id=7", "shop", (), ()),
        ("https://shop.example/item?pid=AB12345&color=001", "shop", (), ("AB12345",)),
    ],
)
def test_link_clues_read_the_shop_the_name_words_and_the_codes_out_of_a_link(url, site, words, codes):
    assert link_clues(url) == LinkClues(site=site, words=words, codes=codes)


def test_link_clues_ignore_a_variant_code_and_the_shops_address_words():
    clues = link_clues("https://shop.example/p/item/blue-wool-scarf-k11")
    assert (clues.words, clues.codes) == (("blue", "wool", "scarf"), ())
