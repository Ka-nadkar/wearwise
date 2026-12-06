"""Price parsing and verification.

Gemini may *read* a price off a page ("59,99 €"). Whether that price is believed is decided here:
the text is parsed by explicit rules, and the same amount must also be found in the page itself.
A price the AI invented therefore never reaches the user.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# Currency signs and ISO codes the parser understands. A bare "$" is read as US dollars.
_SYMBOL_TO_CODE = {
    "€": "EUR",
    "£": "GBP",
    "$": "USD",
    "US$": "USD",
    "CA$": "CAD",
    "C$": "CAD",
    "AU$": "AUD",
    "A$": "AUD",
    "ZŁ": "PLN",
}
_CODES = ("EUR", "GBP", "USD", "CAD", "AUD", "CHF", "SEK", "NOK", "DKK", "PLN")

# A number is either grouped ("1.299,00", "1,299.00", "1 299,00") or plain ("59,99", "59.99", "49").
_NUMBER = r"(?:\d{1,3}(?:[   .,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
_CURRENCY = r"(?:US\$|CA\$|AU\$|C\$|A\$|[€£$]|zł|EUR|GBP|USD|CAD|AUD|CHF|SEK|NOK|DKK|PLN)"
# A currency and its amount stand on one line, and an amount never starts inside a word: otherwise
# a style code such as B75806 at the end of one line would join the € that opens the next.
_GAP = "[ \u00a0\u202f]?"  # a space, or a space that does not break
_PRICE = re.compile(
    rf"(?:(?P<cur1>{_CURRENCY}){_GAP}(?P<num1>{_NUMBER})"
    rf"|(?<![A-Za-z0-9])(?P<num2>{_NUMBER}){_GAP}(?P<cur2>{_CURRENCY})(?![A-Za-z]))",
    re.IGNORECASE,
)

_MIN_AMOUNT = Decimal("0.01")
_MAX_AMOUNT = Decimal("99999")


@dataclass(frozen=True)
class Money:
    """An amount in one currency. ``minor`` is the amount in cents, for exact storage."""

    amount: Decimal
    currency: str

    @property
    def minor(self) -> int:
        return int((self.amount * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))

    def matches(self, other: Money) -> bool:
        """True when both have the same currency and the amounts differ by less than half a cent."""
        return self.currency == other.currency and abs(self.amount - other.amount) < Decimal("0.005")

    def __str__(self) -> str:
        return f"{self.amount:.2f} {self.currency}"


def _currency_code(raw: str) -> str:
    upper = raw.upper()
    return _SYMBOL_TO_CODE.get(upper, upper if upper in _CODES else "")


def _to_decimal(raw: str) -> Decimal | None:
    """Turn a printed number into a Decimal, working out which sign is the decimal separator."""
    text = re.sub(r"[\s  ]", "", raw)
    has_dot, has_comma = "." in text, "," in text
    if has_dot and has_comma:
        # The sign that comes last is the decimal separator, the other one groups thousands.
        decimal_sep = "." if text.rfind(".") > text.rfind(",") else ","
        thousands_sep = "," if decimal_sep == "." else "."
        text = text.replace(thousands_sep, "").replace(decimal_sep, ".")
    elif has_dot or has_comma:
        sep = "." if has_dot else ","
        parts = text.split(sep)
        if len(parts) > 2:
            text = "".join(parts)  # "1.299.000": only thousands separators
        else:
            head, tail = parts
            if len(tail) == 3 and 1 <= len(head) <= 3 and head != "0":
                text = head + tail  # "1.299" is one thousand two hundred ninety-nine
            else:
                text = f"{head}.{tail}"
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def find_prices(text: str | None) -> list[Money]:
    """Return every price in a text, in order of appearance. Amounts outside 0.01..99999 are ignored."""
    prices: list[Money] = []
    for match in _PRICE.finditer(text or ""):
        currency = _currency_code(match.group("cur1") or match.group("cur2"))
        amount = _to_decimal(match.group("num1") or match.group("num2"))
        if currency and amount is not None and _MIN_AMOUNT <= amount <= _MAX_AMOUNT:
            prices.append(Money(amount=amount, currency=currency))
    return prices


def parse_price(text: str | None) -> Money | None:
    """Parse the first price in ``text``, for example "€59.99" or "59,99 €". None if there is none."""
    found = find_prices(text)
    return found[0] if found else None


def price_in_text(price: Money, text: str | None) -> bool:
    """True when the page text itself shows ``price``. This is what makes an AI-read price trustworthy."""
    return any(price.matches(candidate) for candidate in find_prices(text))
