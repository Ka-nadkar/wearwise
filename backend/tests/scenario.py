"""One complete, self-consistent analysis for tests that run the whole pipeline.

A pasted Nike page, a second shop that sells the same shoe for less, a shop selling another model,
and two review pages. Every answer the fake AI gives is something the fake pages really contain,
so nothing is dropped by verification, except the one invented price and the other model.
"""
from app.llm_schemas import (
    OfferProposal,
    OfferProposals,
    ProductExtraction,
    ReviewExtraction,
    ReviewPointProposal,
    SpecExtraction,
)
from tests.fakes import FakeLLM, FakeSearch, hit, page

URL = "https://www.nike.com/t/air-force-1-07-mens-shoes"
FOOTLOCKER = "https://www.footlocker.example/air-force-1"
SPORTSHOP = "https://www.sportshop.example/air-max-90"
BOOTS = "https://www.bootbarn.example/boots"
BLOG = "https://sneakerblog.example/air-force-1-review"
FORUM = "https://forum.example/t/af1-after-a-year"

PAGE_TEXT = (
    "# Nike Air Force 1 '07 Men's Shoes\n"
    "Men's Shoes\n€119.99\n"
    "Colour Shown: White/White\nStyle: CW2288-111\n"
    "Select Size: 40 41 42 43\n"
    "Materials: Leather upper, rubber sole. Made in Vietnam. Wipe clean with a damp cloth.\n"
    "Reviews (128) Great shoe, true to size and very light.\n"
    + "The radiance lives on in the Nike Air Force 1 '07, the basketball original. " * 3
)
FOOTLOCKER_TEXT = "Nike Air Force 1 '07 Men's Shoes - White. Style: CW2288-111. Now only €109.99. Free returns."
SPORTSHOP_TEXT = "Nike Air Max 90 Men's Shoes. Colour: White. €129.99."
BOOTS_TEXT = "Leather work boots. Price €89.00."
BLOG_TEXT = (
    "I wore the Air Force 1 for a year. The leather is thick and lasts, but the shoe runs half a size big "
    "and the sole is stiff at first. Overall a classic. " + "Unrelated filler about delivery and the weather. " * 6
)
FORUM_TEXT = (
    "Honestly very comfortable after the break in period. Sizing is generous so go down half a size. "
    "The white leather scuffs easily and is hard to keep clean. " + "Unrelated filler about delivery and the weather. " * 6
)


def make_search(**kwargs) -> FakeSearch:
    return FakeSearch(
        results={
            "CW2288-111": [hit(FOOTLOCKER, "Nike Air Force 1 '07 Men's Shoes - White")],
            "buy online": [
                hit("https://www.nike.com/t/other", "Nike own page"),
                hit(SPORTSHOP, "Nike Air Max 90 Men's Shoes", "snippet"),
                hit(BOOTS, "Work boots", "snippet"),
            ],
            "reviews": [hit(BLOG, "Air Force 1 review", raw_content=BLOG_TEXT), hit(FORUM, "AF1 after a year", raw_content=FORUM_TEXT)],
        },
        pages={
            URL: page(URL, PAGE_TEXT, images=("https://static.nike.com/photos/af1-side.jpg",)),
            FOOTLOCKER: page(FOOTLOCKER, FOOTLOCKER_TEXT),
            SPORTSHOP: page(SPORTSHOP, SPORTSHOP_TEXT),
            BOOTS: page(BOOTS, BOOTS_TEXT),
        },
        **kwargs,
    )


def make_answers() -> dict:
    """What the fake AI answers for each task. Callers may replace single entries."""
    return {
        "resolve": ProductExtraction(
            is_product_page=True,
            title="Nike Air Force 1 '07 Men's Shoes",
            brand="Nike",
            category="sneakers",
            color="White/White",
            sku="CW2288-111",
            price_text="€119.99",
            image_url=None,
        ),
        "prices": OfferProposals(
            offers=[
                OfferProposal(candidate_id=1, same_product=True, price_text="€109.99"),
                OfferProposal(candidate_id=2, same_product=False, price_text="€129.99"),
                OfferProposal(candidate_id=3, same_product=True, price_text="€19.99"),  # not on the page
            ]
        ),
        # source 1 is the pasted page (it mentions reviews), 2 the blog, 3 the forum
        "reviews": ReviewExtraction(
            sentiment_score=0.4,
            summary="Buyers like the leather and the comfort, but say it runs big.",
            pros=[
                ReviewPointProposal(text="Durable thick leather", quote="The leather is thick and lasts", source_id=2),
                ReviewPointProposal(text="Comfortable once broken in", quote="very comfortable after the break in period", source_id=3),
            ],
            cons=[ReviewPointProposal(text="Runs big", quote="the shoe runs half a size big", source_id=2)],
        ),
        "specs": SpecExtraction(
            materials=["Leather upper", "rubber sole"],
            sizes=["41", "42", "XXL"],  # XXL is not on the page
            care=["Wipe clean with a damp cloth"],
            fit=None,
            origin="Made in Vietnam",
            features=[],
        ),
    }


def make_llm(**replacements) -> FakeLLM:
    answers = make_answers()
    answers.update(replacements)
    return FakeLLM(answers)
