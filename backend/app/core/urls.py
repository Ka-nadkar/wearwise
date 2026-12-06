"""URL checks for the link a user pastes.

The link is only ever handed to Tavily, which fetches the page on its own servers, so the risk of
server-side request forgery is small. We still refuse local and private addresses: a shop product
page never lives there, and rejecting them early gives a clearer error message.
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from app.core.text import STOPWORDS

MAX_URL_LENGTH = 2048

# Query parameters that only track marketing campaigns. Everything else (colour, size, variant
# parameters) is kept, because many shops select the product variant through them.
_TRACKING_PARAMS = frozenset({"gclid", "fbclid", "msclkid", "mc_cid", "mc_eid", "igshid", "yclid", "_ga"})

# Second-level labels that make "example.co.uk" one registered domain.
_SECOND_LEVEL = frozenset({"co", "com", "org", "net", "ac", "gov"})


def hostname(url: str) -> str:
    """Return the lower-case host of a URL without a leading "www.". Empty string if there is none."""
    host = (urlsplit(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def registered_domain(host: str) -> str:
    """Return the shop's own domain, e.g. "shop.example.co.uk" -> "example.co.uk".

    A small heuristic instead of the full public suffix list, which would be another dependency.
    It is only used to tell "another shop" from "the same shop".
    """
    labels = host.lower().split(".")
    if len(labels) >= 3 and labels[-2] in _SECOND_LEVEL and len(labels[-1]) == 2:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:]) if len(labels) >= 2 else host.lower()


def is_private_host(host: str) -> bool:
    """True for localhost, single-label names and private, loopback or reserved IP addresses."""
    if not host or host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return True
    try:
        address = ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return "." not in host  # "intranet" is not a public shop
    return (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_reserved
        or address.is_multicast
        or address.is_unspecified
    )


def normalize_url(raw: str) -> str:
    """Return a canonical form of a product link, so the same product always has the same key.

    The scheme defaults to https, the host is lower-cased, the fragment and campaign-tracking
    parameters are dropped and the remaining parameters are sorted.

    Raises:
        ValueError: if the text is not a usable http(s) link. The message is safe to show to users.
    """
    text = (raw or "").strip()
    if not text:
        raise ValueError("Please paste a product link.")
    if len(text) > MAX_URL_LENGTH:
        raise ValueError("That link is too long.")
    if "://" not in text:
        if ":" in text.split("/", 1)[0]:
            raise ValueError("Please paste a link that starts with http:// or https://.")
        text = "https://" + text
    parts = urlsplit(text)
    if parts.scheme not in ("http", "https"):
        raise ValueError("Please paste a link that starts with http:// or https://.")
    host = (parts.hostname or "").lower()
    if not host:
        raise ValueError("That does not look like a web address.")
    if is_private_host(host):
        raise ValueError("Please paste the public link of a product page, not a local address.")
    query = sorted(
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if not key.lower().startswith("utm_") and key.lower() not in _TRACKING_PARAMS
    )
    port = f":{parts.port}" if parts.port and parts.port not in (80, 443) else ""
    return urlunsplit((parts.scheme, host + port, parts.path or "/", urlencode(query), ""))


def url_key(url: str) -> str:
    """A key for asking "do these two links point at the same page?".

    It is the normalised link, or the text itself when that is not a usable link. Unlike
    ``normalize_url`` it never raises, so it is safe on whatever a search engine returns.
    """
    try:
        return normalize_url(url)
    except ValueError:
        return url


@dataclass(frozen=True)
class LinkClues:
    """What a product link itself says about the product.

    Most shops write the product's name and its style or article code into the link, as in
    adidas.com/us/samba-og-shoes/B75806.html. When the page behind a link cannot be read, these
    clues are what is left to find the product by.
    """

    site: str  # the shop's name, from its domain: "adidas"
    words: tuple[str, ...]  # the name words of the link's slug: ("samba", "og", "shoes")
    codes: tuple[str, ...]  # style or article codes: ("B75806",)


_FILE_EXTENSION = re.compile(r"\.(?:html?|php|aspx?|jsp)$", re.IGNORECASE)
_LOCALE = re.compile(r"^[a-z]{2}(?:[-_][a-z]{2})?$", re.IGNORECASE)  # "us", "en-gb", "en_US"
_SEPARATOR = re.compile(r"[-_.+,\s]+")
# Words of the shops' address schemes, which say nothing about the product.
_PATH_WORDS = frozenset(
    "p t dp pd pdp prd product products productpage item items detail details catalog catalogue "
    "collection collections category categories html www".split()
)
MAX_LINK_CODES = 3


def _is_code(text: str) -> bool:
    """A style or article code: five or more letters and digits, at least one of them a digit.

    Dashes may join pieces when every piece has a digit or is very short, so "CW2288-111" is one
    code while "air-force-1" is a name. Codes are written in one case; a mix such as "E5NnNyBr"
    is a shop's internal page id, which no other page would show.
    """
    pieces = [piece for piece in re.split(r"[-_]", text) if piece]
    compact = "".join(pieces)
    return (
        5 <= len(compact) <= 24
        and compact.isascii()
        and compact.isalnum()
        and any(ch.isdigit() for ch in compact)
        and not (any(ch.islower() for ch in compact) and any(ch.isupper() for ch in compact))
        and all(len(piece) <= 3 or any(ch.isdigit() for ch in piece) for piece in pieces)
    )


def link_clues(url: str) -> LinkClues:
    """Read the shop's name, the product's name words and its codes out of a product link.

    The name comes from the path segment with the most words, because that is the product's slug;
    the other segments are mostly categories. Locale segments ("en-gb") and address words ("p",
    "products") are skipped, and a variant code such as "k11" is neither a word nor a code.
    """
    parts = urlsplit(url)
    site = registered_domain(hostname(url)).split(".")[0]
    codes: list[str] = []
    words: list[str] = []
    for raw in parts.path.split("/"):
        segment = _FILE_EXTENSION.sub("", unquote(raw)).strip()
        if not segment or _LOCALE.match(segment):
            continue
        if _is_code(segment):
            codes.append(segment)
            continue
        segment_words: list[str] = []
        for piece in _SEPARATOR.split(segment):
            if _is_code(piece):
                codes.append(piece)
            elif piece.isalpha() or (piece.isdigit() and len(piece) <= 4):  # model numbers: "501", "70"
                word = piece.lower()
                if word not in _PATH_WORDS and word not in STOPWORDS and (len(word) > 1 or word.isdigit()):
                    segment_words.append(word)
        if len(segment_words) >= 2 and len(segment_words) >= len(words):
            words = segment_words
    codes += [value for _, value in parse_qsl(parts.query) if _is_code(value)]
    return LinkClues(
        site=site, words=tuple(dict.fromkeys(words)), codes=tuple(dict.fromkeys(codes))[:MAX_LINK_CODES]
    )
