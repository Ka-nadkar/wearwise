"""Tests for the prices agent: invented prices and wrong matches never reach the user."""
import pytest

from app.agents.prices import Candidate, build_prompt, pick_candidates, run_prices, search_queries, summarise, verify_offers
from app.clients.base import ExternalServiceError
from app.llm_schemas import OfferProposal, OfferProposals
from app.schemas import Offer, ProductCore
from tests.fakes import FakeLLM, FakeSearch, hit, page

ORIGIN_URL = "https://www.nike.com/t/air-force-1-07-mens-shoes"
CORE = ProductCore(
    url=ORIGIN_URL,
    retailer="nike.com",
    title="Nike Air Force 1 '07 Men's Shoes",
    brand="Nike",
    category="sneakers",
    color="White/White",
    sku="CW2288-111",
    price=119.99,
    currency="EUR",
    price_verified=True,
)

FOOTLOCKER = "https://www.footlocker.example/air-force-1"
SPORTSHOP = "https://www.sportshop.example/air-max-90"
BOOTS = "https://www.bootbarn.example/boots"

FOOTLOCKER_TEXT = "Nike Air Force 1 '07 Men's Shoes - White. Style: CW2288-111. Now only €109.99. Free returns."
SPORTSHOP_TEXT = "Nike Air Max 90 Men's Shoes. Colour: White. €129.99."
BOOTS_TEXT = "Leather work boots. Price €89.00."


def candidates():
    return [
        Candidate(1, FOOTLOCKER, "Nike Air Force 1 '07 Men's Shoes - White", FOOTLOCKER_TEXT),
        Candidate(2, SPORTSHOP, "Nike Air Max 90 Men's Shoes", SPORTSHOP_TEXT),
        Candidate(3, BOOTS, "Work boots", BOOTS_TEXT),
    ]


def test_the_style_code_query_comes_first_and_the_brand_is_not_repeated():
    assert search_queries(CORE) == ["Nike CW2288-111 sneakers", "Nike Air Force 1 '07 Men's Shoes buy online"]


def test_without_a_style_code_only_the_name_is_searched():
    core = CORE.model_copy(update={"sku": None, "brand": "Levi's", "title": "501 Original Jeans"})
    assert search_queries(core) == ["Levi's 501 Original Jeans buy online"]


def test_pick_candidates_keeps_other_shops_only_once_and_skips_rejected_links():
    hits = [
        hit("https://www.nike.com/t/other-page", "Nike own page"),
        hit("https://www.reddit.com/r/sneakers/post", "Reddit"),
        hit(FOOTLOCKER + "?utm_source=ads", "Foot Locker"),
        hit(FOOTLOCKER, "Foot Locker again"),
        hit("https://footlocker.example/another", "Foot Locker second page"),
        hit(SPORTSHOP, "Sports shop"),
        hit("https://rejected.example/af1", "Rejected shop"),
    ]
    chosen = pick_candidates(hits, origin_url=ORIGIN_URL, exclude_urls=["https://rejected.example/af1"])
    assert [h.title for h in chosen] == ["Foot Locker", "Sports shop"]


def test_pick_candidates_respects_the_limit():
    hits = [hit(f"https://shop{n}.example/p", f"Shop {n}") for n in range(10)]
    assert len(pick_candidates(hits, origin_url=ORIGIN_URL, limit=3)) == 3


@pytest.mark.parametrize(
    "url",
    [
        "https://www.ebay.com/itm/1",
        "https://www.ebay.de/itm/2",
        "https://www.ebay.co.uk/itm/3",
        "https://ar.ebay.com/b/Nike-Air-Force-1/4",
        "https://www.etsy.com/listing/5",
        "https://www.vinted.fr/items/6",
        "https://stockx.com/nike-air-force-1-low-white-07",
        "https://www.idealo.de/preisvergleich/OffersOfProduct/7.html",
        "https://www.sneakerjagers.com/en/s/nike-air-force-1/8",
        "https://pricespy.co.uk/product.php?p=3341513",
        "https://geizhals.eu/nike-air-force-1-07-a3335205.html",
        "https://www.klarna.com/us/shopping/pl/cl337/4640820/Shoes/Nike-Air-Force-1",
        "https://www.reddit.com/r/sneakers/comments/9",
    ],
)
def test_marketplaces_price_comparisons_and_discussions_are_not_other_shops(url):
    assert pick_candidates([hit(url, "Not a shop")], origin_url=ORIGIN_URL) == []


def test_a_shop_whose_name_only_contains_a_marketplace_name_is_still_a_shop():
    chosen = pick_candidates([hit("https://www.goatsneakers.example/p", "Goat Sneakers")], origin_url=ORIGIN_URL)
    assert [h.title for h in chosen] == ["Goat Sneakers"]


def test_verify_offers_drops_invented_prices_wrong_models_and_unknown_candidates():
    proposals = [
        OfferProposal(candidate_id=1, same_product=True, price_text="€109.99"),  # real
        OfferProposal(candidate_id=2, same_product=False, price_text="€129.99"),  # another model
        OfferProposal(candidate_id=3, same_product=True, price_text="€19.99"),  # price not on the page
        OfferProposal(candidate_id=99, same_product=True, price_text="€1.00"),  # unknown candidate
        OfferProposal(candidate_id=1, same_product=True, price_text="€109.99"),  # duplicate
    ]
    offers = verify_offers(CORE, candidates(), proposals)
    assert [(o.url, o.price, o.currency, o.level) for o in offers] == [(FOOTLOCKER, 109.99, "EUR", "confirmed")]
    assert "Same style code (CW2288-111)" in offers[0].reasons
    assert offers[0].retailer == "footlocker.example"


def test_verify_offers_ignores_a_price_without_a_currency_sign():
    proposals = [OfferProposal(candidate_id=1, same_product=True, price_text="109.99")]
    assert verify_offers(CORE, candidates(), proposals) == []


def offer(url, price, level="confirmed", currency="EUR"):
    return Offer(url=url, retailer="r", title="t", price=price, currency=currency, confidence=0.9, level=level)


def test_summarise_picks_the_cheapest_confirmed_offer_and_reports_the_saving():
    panel = summarise(CORE, [offer("a", 110.0), offer("b", 100.0), offer("c", 90.0, level="possible")])
    assert panel.status == "ok"
    assert panel.best_offer_url == "b"  # the cheaper "possible" offer is never the best price
    assert panel.savings == 19.99


def test_summarise_reports_no_saving_when_the_original_is_cheapest():
    panel = summarise(CORE, [offer("a", 130.0)])
    assert panel.best_offer_url == "a"
    assert panel.savings is None


def test_summarise_ignores_other_currencies_for_the_best_price():
    panel = summarise(CORE, [offer("a", 50.0, currency="GBP"), offer("b", 115.0)])
    assert panel.best_offer_url == "b"


def test_summarise_without_an_original_price_uses_the_most_common_currency():
    core = CORE.model_copy(update={"price": None, "currency": None})
    panel = summarise(core, [offer("a", 50.0, currency="GBP"), offer("b", 115.0), offer("c", 112.0)])
    assert (panel.currency, panel.best_offer_url, panel.savings) == ("EUR", "c", None)


def test_summarise_with_no_offers_says_there_is_not_enough_data():
    panel = summarise(CORE, [])
    assert panel.status == "insufficient_data"
    assert panel.origin_price == 119.99


def test_the_prompt_lists_the_original_and_every_candidate():
    prompt = build_prompt(CORE, candidates())
    assert "Style code: CW2288-111" in prompt and "Price: 119.99 EUR" in prompt
    assert "--- CANDIDATE 2 ---" in prompt and SPORTSHOP in prompt


def make_search(**kwargs):
    return FakeSearch(
        results={
            "CW2288-111": [hit(FOOTLOCKER, "Nike Air Force 1 '07 Men's Shoes - White")],
            "buy online": [
                hit("https://www.nike.com/t/other", "Nike own page"),
                hit(SPORTSHOP, "Nike Air Max 90 Men's Shoes", "snippet"),
                hit(BOOTS, "Work boots", "snippet"),
            ],
        },
        pages={FOOTLOCKER: page(FOOTLOCKER, FOOTLOCKER_TEXT), SPORTSHOP: page(SPORTSHOP, SPORTSHOP_TEXT), BOOTS: page(BOOTS, BOOTS_TEXT)},
        **kwargs,
    )


def answer():
    return OfferProposals(
        offers=[
            OfferProposal(candidate_id=1, same_product=True, price_text="€109.99"),
            OfferProposal(candidate_id=2, same_product=False, price_text="€129.99"),
            OfferProposal(candidate_id=3, same_product=True, price_text="€19.99"),
        ]
    )


async def test_run_prices_returns_only_verified_offers_with_the_best_price():
    search, llm = make_search(), FakeLLM({"prices": answer()})
    panel = await run_prices(CORE, search, llm)
    assert panel.status == "ok"
    assert [o.url for o in panel.offers] == [FOOTLOCKER]
    assert (panel.best_offer_url, panel.savings) == (FOOTLOCKER, 10.0)
    assert llm.tasks() == ["prices"]
    assert search.extractions == [[FOOTLOCKER, SPORTSHOP, BOOTS]]  # the origin shop was skipped
    assert FOOTLOCKER in llm.calls[0]["prompt"]


async def test_run_prices_skips_links_the_user_rejected():
    search, llm = make_search(), FakeLLM({"prices": answer()})
    await run_prices(CORE, search, llm, exclude_urls=[FOOTLOCKER])
    assert search.extractions == [[SPORTSHOP, BOOTS]]


async def test_run_prices_reports_insufficient_data_when_nothing_can_be_verified():
    llm = FakeLLM({"prices": OfferProposals(offers=[OfferProposal(candidate_id=3, same_product=True, price_text="€19.99")])})
    panel = await run_prices(CORE, make_search(), llm)
    assert panel.status == "insufficient_data"
    assert panel.offers == []


async def test_run_prices_does_not_call_gemini_without_candidates():
    llm = FakeLLM({"prices": answer()})
    panel = await run_prices(CORE, FakeSearch(), llm)
    assert panel.status == "insufficient_data"
    assert llm.calls == []


async def test_run_prices_falls_back_to_snippets_when_pages_cannot_be_read():
    search = make_search(extract_error=ExternalServiceError("tavily", "down"))
    llm = FakeLLM({"prices": answer()})
    panel = await run_prices(CORE, search, llm)
    # the snippets show no price, so nothing can be verified, but the panel still answers
    assert panel.status == "insufficient_data"
    assert llm.tasks() == ["prices"]
