"""Tests for the identifier: a product whose page cannot be read is found from its link, and only proven facts survive."""
import pytest

from app import limits
from app.agents.identifier import (
    NOT_FOUND,
    Candidate,
    code_found,
    codes_agree,
    identify_product,
    names_agree,
    rank_pages,
    searchable,
    verify_identification,
)
from app.agents.resolver import ResolveError
from app.core.urls import LinkClues, link_clues
from app.llm_schemas import ProductIdentification
from tests.fakes import FakeLLM, FakeSearch, hit

URL = "https://www.adidas.com/us/samba-og-shoes/B75806.html"
CLUES = link_clues(URL)
SHOP = "https://www.sneakerstore.example/adidas-samba-og"
SHOP_TEXT = (
    "adidas Originals Samba OG Shoes\nCloud White / Core Black / Clear Granite\nArticle number: B75806\n€110.00\n"
    "Upper: leather. Sole: rubber. Sizes: 40 41 42.\n" + "Free delivery on orders over €50. " * 6
)
PHOTO = "https://cdn.sneakerstore.example/products/b75806-side.jpg"
GAZELLE_TEXT = (
    "adidas Gazelle Indoor Shoes\nBlue\nArticle number: IG4996\n€120.00\n"
    "You may also like: Samba OG B75806\n" + "Free delivery on orders over €50. " * 6
)
ZALANDO = "https://en.zalando.de/levis-501-original-fit-jeans-straight-leg-stonewash-le222n0ik-k11.html"
LEVIS_TEXT = "Levi's 501 Original Fit Jeans\nStonewash\nStyle 00501-0114\n€119.95\n" + "Free returns within 30 days. " * 8


def identification(**changes) -> ProductIdentification:
    values = {
        "source": 1,
        "title": "adidas Originals Samba OG Shoes",
        "brand": "adidas",
        "category": "sneakers",
        "color": "Cloud White / Core Black / Clear Granite",
        "sku": "B75806",
        "price_text": "€110.00",
        "image_url": None,
    }
    values.update(changes)
    return ProductIdentification(**values)


def candidate(url=SHOP, text=SHOP_TEXT, *, own_page=False, code_match=True, images=(PHOTO,)) -> Candidate:
    return Candidate(url, "adidas Samba OG", text, images, own_page, code_match, 1.0)


def test_a_code_in_the_link_is_always_worth_a_search():
    assert searchable(CLUES, page_was_read=True)


def test_name_words_alone_are_worth_a_search_only_when_the_page_could_not_be_read():
    clues = LinkClues(site="shop", words=("classic", "leather", "sneaker"), codes=())
    assert searchable(clues, page_was_read=False)
    assert not searchable(clues, page_was_read=True)  # Gemini read it and saw no product: a category page
    assert not searchable(LinkClues(site="shop", words=("mens", "shoes"), codes=()), page_was_read=False)


@pytest.mark.parametrize(
    ("code", "text", "found"),
    [
        ("005010114", "Style 00501-0114", True),  # other separators
        ("162050MP", "Converse Chuck 70 Hi 162050C", True),  # the shop's own letters at the end differ
        ("M9160MP", "Chuck Taylor All Star High Top M9160C", True),
        ("M9160MP", "Article M91601", False),  # a digit after the stem is another number
        ("B75806", "Article number: B758061", False),  # a longer number is another code
        ("B75806", "Article number: XB75806", False),
        ("12345", "Now only €123.45", False),  # a price is not a code
        ("B75806", "https://www.adidas.co.uk/samba-og-shoes/B75806.html", True),
    ],
)
def test_a_code_is_found_only_as_a_whole(code, text, found):
    assert code_found(code, text) is found


@pytest.mark.parametrize(
    ("first", "second", "agree"),
    [
        ("B75806", "b75806", True),
        ("CW2288-111", "CW2288", True),
        ("162050C", "162050MP", True),
        ("M9160C", "M9160MP", True),
        ("M9160C", "M7650C", False),
        ("IG4996", "B75806", False),
    ],
)
def test_style_codes_agree_when_one_extends_the_other_or_only_the_shops_letters_differ(first, second, agree):
    assert codes_agree(first, second) is agree


def test_a_name_agrees_with_a_link_that_carries_nearly_all_its_words():
    assert names_agree("Levi's 501 Original Fit Jeans", link_clues(ZALANDO))
    assert names_agree("adidas Samba OG Shoes", CLUES)  # the brand is the shop's own name


@pytest.mark.parametrize(
    ("title", "words"),
    [
        ("Trainers", ("shoes", "boots", "trainers")),  # a category link fits any trainer
        ("Nike Pegasus 41 Men's Running Shoes", ("mens", "running", "shoes")),  # the name has words the link lacks
    ],
)
def test_a_name_does_not_agree_with_a_link_that_only_names_a_category(title, words):
    assert not names_agree(title, LinkClues(site="shop", words=words, codes=()))


def test_pages_are_ranked_the_pasted_page_first_then_by_code_then_by_name():
    hits = [
        hit("https://blog.example/weather", "Weather", raw_content="Sunny all week. " * 30),  # nothing in common
        hit("https://www.store.example/samba-og", "adidas Samba OG Shoes", raw_content="Samba OG shoes in white. " * 20),
        hit(SHOP, "adidas Samba OG", raw_content=SHOP_TEXT),
        hit(SHOP, "adidas Samba OG (again)", raw_content=SHOP_TEXT),  # the same page twice
        hit("https://tiny.example/samba", "Samba OG B75806", raw_content="too short"),
        hit(URL, "Samba OG Shoes | adidas US", raw_content="Samba OG Shoes. " * 30),
    ]
    ranked = rank_pages(URL, CLUES, hits)
    assert [c.url for c in ranked] == [URL, SHOP, "https://www.store.example/samba-og"]
    assert [(c.own_page, c.code_match) for c in ranked] == [(True, True), (False, True), (False, False)]


def test_no_more_pages_are_compared_than_the_limit():
    hits = [hit(f"https://shop{n}.example/samba", "Samba OG", raw_content=SHOP_TEXT) for n in range(6)]
    assert len(rank_pages(URL, CLUES, hits)) == limits.MAX_IDENTIFY_PAGES


def test_a_page_with_the_links_code_gives_the_product_but_never_its_price():
    core, chosen = verify_identification(URL, CLUES, identification(), [candidate()])
    assert chosen.url == SHOP
    assert (core.url, core.retailer, core.identified_from) == (URL, "adidas.com", SHOP)
    assert (core.title, core.brand, core.sku) == ("adidas Originals Samba OG Shoes", "adidas", "B75806")
    assert core.color == "Cloud White / Core Black / Clear Granite"
    assert core.image_url == PHOTO
    assert (core.price, core.currency, core.price_verified) == (None, None, False)  # that is the other shop's price


def test_a_page_without_pictures_borrows_the_photo_of_another_page_with_the_same_code():
    other_photo = "https://img.othershop.example/samba-og-b75806.jpg"
    pages = [
        candidate(images=()),
        Candidate("https://related.example/x", "Gazelle", GAZELLE_TEXT, ("https://related.example/gazelle.jpg",), False, True, 0.3),
        candidate("https://www.othershop.example/samba", images=("https://www.othershop.example/logo.png", other_photo)),
    ]
    core, _ = verify_identification(URL, CLUES, identification(), pages)
    assert core.image_url == other_photo  # not the logo, and not a page that only mentions the code


def test_the_search_engines_copy_of_the_pasted_page_keeps_its_price():
    page = candidate(URL, SHOP_TEXT, own_page=True)
    core, _ = verify_identification(URL, CLUES, identification(), [page])
    assert core.identified_from is None
    assert (core.price, core.currency, core.price_verified) == (110.0, "EUR", True)


@pytest.mark.parametrize(
    "proposal",
    [
        identification(source=None),
        identification(source=2),  # there is only one page
        identification(title="Nike Air Max 90 Essential"),  # not on the page
    ],
)
def test_an_identification_the_pages_do_not_support_is_refused(proposal):
    with pytest.raises(ResolveError) as refused:
        verify_identification(URL, CLUES, proposal, [candidate()])
    assert refused.value.message == NOT_FOUND


def test_a_page_that_lists_the_code_only_among_other_products_proves_nothing():
    gazelle = identification(title="adidas Gazelle Indoor Shoes", sku="IG4996", color="Blue")
    with pytest.raises(ResolveError):
        verify_identification(URL, CLUES, gazelle, [candidate(text=GAZELLE_TEXT)])


def test_a_page_found_by_name_keeps_only_what_is_certain_for_the_linked_variant():
    clues = link_clues(ZALANDO)
    proposal = identification(
        title="Levi's 501 Original Fit Jeans", brand="Levi's", color="Stonewash", sku="00501-0114", price_text="€119.95"
    )
    page = candidate("https://www.levi.example/501", LEVIS_TEXT, code_match=False)
    core, _ = verify_identification(ZALANDO, clues, proposal, [page])
    assert (core.title, core.brand, core.color) == ("Levi's 501 Original Fit Jeans", "Levi's", "Stonewash")
    assert core.sku is None  # the link's own code is Zalando's, so this code may be another wash
    assert core.image_url is None  # the photo may show another wash
    assert core.price is None


async def test_identify_product_searches_the_link_and_its_words_and_asks_the_ai_once():
    search = FakeSearch(
        results={
            "https://www.adidas.com": [hit(SHOP, "adidas Samba OG", raw_content=SHOP_TEXT, images=(PHOTO,))],
            "samba og shoes": [hit(SHOP, "adidas Samba OG", raw_content=SHOP_TEXT, images=(PHOTO,))],
        }
    )
    llm = FakeLLM({"identify": identification()})
    resolved = await identify_product(URL, CLUES, search, llm)
    assert search.searches == [URL, "adidas samba og shoes B75806"]
    assert search.raw_content_asked == [True, True]
    assert llm.tasks() == ["identify"] and "PAGE 1: " + SHOP in llm.calls[0]["prompt"]
    assert resolved.core.identified_from == SHOP
    assert "Article number: B75806" in resolved.page_text  # the specs are read from the page that proved it


async def test_identify_product_gives_up_without_asking_the_ai_when_nothing_fits():
    llm = FakeLLM({"identify": identification()})
    with pytest.raises(ResolveError) as refused:
        await identify_product(URL, CLUES, FakeSearch(), llm)
    assert refused.value.message == NOT_FOUND
    assert llm.calls == []
