"""Tests for the checks applied to the product link a user pastes."""
import pytest

from app.core.urls import hostname, is_private_host, normalize_url, registered_domain, url_key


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
