"""URL checks for the link a user pastes.

The link is only ever handed to Tavily, which fetches the page on its own servers, so the risk of
server-side request forgery is small. We still refuse local and private addresses: a shop product
page never lives there, and rejecting them early gives a clearer error message.
"""
from __future__ import annotations

import ipaddress
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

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
