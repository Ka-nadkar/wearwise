"""Tests for the resolver: only facts that the page text supports survive."""
import pytest

from app.agents.resolver import PageUnreadable, ResolveError, resolve_product, verify_extraction
from app.llm_schemas import ProductExtraction
from tests.fakes import FakeLLM, FakeSearch, page

URL = "https://www.nike.com/t/air-force-1-07-mens-shoes"
PAGE_TEXT = (
    "# Nike Air Force 1 '07 Men's Shoes\n"
    "Men's Shoes\n€119.99\n"
    "Colour Shown: White/White\nStyle: CW2288-111\n"
    "The radiance lives on in the Nike Air Force 1 '07, the basketball original. " * 3
)


def proposal(**changes) -> ProductExtraction:
    values = {
        "is_product_page": True,
        "title": "Nike Air Force 1 '07 Men's Shoes",
        "brand": "Nike",
        "category": "sneakers",
        "color": "White/White",
        "sku": "CW2288-111",
        "price_text": "€119.99",
        "image_url": None,
    }
    values.update(changes)
    return ProductExtraction(**values)


def test_facts_found_on_the_page_are_kept_and_the_price_is_marked_verified():
    core = verify_extraction(URL, proposal(), PAGE_TEXT)
    assert core.title == "Nike Air Force 1 '07 Men's Shoes"
    assert core.retailer == "nike.com"
    assert (core.brand, core.color, core.sku, core.category) == ("Nike", "White/White", "CW2288-111", "sneakers")
    assert (core.price, core.currency, core.price_verified) == (119.99, "EUR", True)


def test_a_price_that_is_not_on_the_page_is_dropped():
    core = verify_extraction(URL, proposal(price_text="€49.99"), PAGE_TEXT)
    assert (core.price, core.currency, core.price_verified) == (None, None, False)


def test_a_price_without_a_currency_is_dropped():
    assert verify_extraction(URL, proposal(price_text="119.99"), PAGE_TEXT).price_verified is False


def test_invented_brand_colour_and_style_code_are_dropped():
    core = verify_extraction(URL, proposal(brand="Gucci", color="Neon green", sku="ZZ9999-000"), PAGE_TEXT)
    assert (core.brand, core.color, core.sku) == (None, None, None)


def test_a_brand_is_accepted_when_it_is_the_shop_itself():
    core = verify_extraction("https://www.adidas.de/x", proposal(title="Samba OG", brand="adidas"), "Samba OG shoes")
    assert core.brand == "adidas"


def test_a_page_that_is_not_a_product_page_is_refused():
    with pytest.raises(ResolveError, match="single product page"):
        verify_extraction(URL, proposal(is_product_page=False), PAGE_TEXT)


def test_a_missing_title_is_refused():
    with pytest.raises(ResolveError, match="single product page"):
        verify_extraction(URL, proposal(title=None), PAGE_TEXT)


def test_a_title_that_is_not_on_the_page_is_refused():
    with pytest.raises(ResolveError, match="could not confirm the product name"):
        verify_extraction(URL, proposal(title="Completely different luxury handbag"), PAGE_TEXT)


def test_the_image_gemini_names_is_used_when_the_page_shows_it():
    image = "https://static.nike.com/a/images/af1.jpg"
    core = verify_extraction(URL, proposal(image_url=image), PAGE_TEXT, images=(image,))
    assert core.image_url == image


def test_an_invented_image_is_replaced_by_the_first_photo_the_page_has():
    images = ("https://static.nike.com/logo.png", "https://static.nike.com/photos/af1-side.jpg")
    core = verify_extraction(URL, proposal(image_url="https://made.up/af1.jpg"), PAGE_TEXT, images=images)
    assert core.image_url == "https://static.nike.com/photos/af1-side.jpg"


def test_a_shops_promotion_banners_are_not_taken_for_the_product_photo():
    menu_banners = (
        "https://content.shop.com/promo_upload/2026/Flyout_general.jpg",
        "https://content.shop.com/promo_upload/2026/Flyout_men.jpeg",
    )
    assert verify_extraction(URL, proposal(), PAGE_TEXT, images=menu_banners).image_url is None


def test_a_product_photo_listed_after_the_promotion_banners_is_still_found():
    images = ("https://content.shop.com/promo_upload/2026/Flyout_men.jpg", "https://cdn.shop.com/items/af1-side.jpg")
    assert verify_extraction(URL, proposal(), PAGE_TEXT, images=images).image_url == "https://cdn.shop.com/items/af1-side.jpg"


def test_no_image_is_better_than_a_doubtful_one():
    core = verify_extraction(URL, proposal(image_url="https://made.up/af1.jpg"), PAGE_TEXT, images=("https://x/logo.png", "not a url"))
    assert core.image_url is None


async def test_resolve_product_reads_the_page_and_asks_gemini_once():
    search = FakeSearch(pages={URL: page(URL, PAGE_TEXT)})
    llm = FakeLLM({"resolve": proposal()})
    resolved = await resolve_product(URL, search, llm)
    assert resolved.core.sku == "CW2288-111"
    assert resolved.page_text == PAGE_TEXT
    assert search.extractions == [[URL]]
    assert llm.tasks() == ["resolve"]
    assert URL in llm.calls[0]["prompt"] and "CW2288-111" in llm.calls[0]["prompt"]


@pytest.mark.parametrize("pages", [{}, {URL: page(URL, "too short")}])
async def test_an_unreadable_page_is_reported_without_calling_gemini(pages):
    llm = FakeLLM({"resolve": proposal()})
    with pytest.raises(PageUnreadable, match="could not read that page"):
        await resolve_product(URL, FakeSearch(pages=pages), llm)
    assert llm.calls == []
