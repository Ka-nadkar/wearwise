"""Tests for the reviews agent: a pro or con survives only when its quote is really on the page."""
import pytest

from app import limits
from app.agents.reviews import (
    NOT_ENOUGH,
    Source,
    build_prompt,
    collect_sources,
    review_excerpt,
    run_reviews,
    search_query,
    sentiment,
    verify_points,
    verify_reviews,
)
from app.clients.base import ExternalServiceError
from app.llm_schemas import ReviewExtraction, ReviewPointProposal
from app.schemas import ProductCore, ReviewPoint
from tests.fakes import FakeLLM, FakeSearch, hit

ORIGIN_URL = "https://www.nike.com/t/air-force-1-07-mens-shoes"
CORE = ProductCore(url=ORIGIN_URL, retailer="nike.com", title="Nike Air Force 1 '07 Men's Shoes", brand="Nike")

BLOG = "https://sneakerblog.example/air-force-1-review"
FORUM = "https://forum.example/t/af1-after-a-year"


def padded(text: str) -> str:
    """Page text is never just the sentence a test cares about."""
    return text + " " + "Unrelated filler about delivery and the weather today. " * 6


BLOG_TEXT = padded(
    "I wore the Air Force 1 for a year. The leather is thick and lasts, but the shoe runs half a size big "
    "and the sole is stiff at first. Overall a classic."
)
FORUM_TEXT = padded(
    "Honestly very comfortable after the break in period. Sizing is generous so go down half a size. "
    "The white leather scuffs easily and is hard to keep clean."
)
SHOP_PAGE = padded("Nike Air Force 1 '07. The radiance lives on.") * 3 + " Reviews (128) Great shoe, true to size and very light."

SOURCES = [Source(1, BLOG, "Air Force 1 review", BLOG_TEXT, "web page"), Source(2, FORUM, "AF1 after a year", FORUM_TEXT, "web page")]


def point(text, quote, source_id):
    return ReviewPointProposal(text=text, quote=quote, source_id=source_id)


GOOD_PROS = [
    point("Durable thick leather", "The leather is thick and lasts", 1),
    point("Comfortable once broken in", "very comfortable after the break in period", 2),
]
GOOD_CONS = [
    point("Runs big", "the shoe runs half a size big", 1),
    point("Scuffs easily", "The white leather scuffs easily and is hard to keep clean", 2),
]


def extraction(score=0.4, summary="Buyers like the leather and comfort but say it runs big.", pros=None, cons=None):
    return ReviewExtraction(
        sentiment_score=score,
        summary=summary,
        pros=GOOD_PROS if pros is None else pros,
        cons=GOOD_CONS if cons is None else cons,
    )


# --- choosing sources -------------------------------------------------------------------------


def test_a_short_page_is_returned_whole():
    assert review_excerpt("  short text  ") == "short text"


def test_a_long_page_is_cut_from_its_review_heading():
    text = "Product description. " * 200 + "Customer Reviews 4.5 stars. Great shoe." + " More text." * 400
    excerpt = review_excerpt(text, limit=500)
    assert len(excerpt) == 500
    assert "Customer Reviews" in excerpt[:100]


def test_a_long_page_without_a_review_heading_is_cut_from_the_start():
    text = "Plain description of the shoe. " * 200
    assert review_excerpt(text, limit=300) == text[:300]


def test_the_shop_page_is_the_first_source_when_it_shows_reviews():
    sources = collect_sources(CORE, SHOP_PAGE, [hit(BLOG, "Blog", raw_content=BLOG_TEXT)])
    assert [(s.id, s.url, s.kind) for s in sources] == [
        (1, ORIGIN_URL, "the shop's own product page"),
        (2, BLOG, "web page"),
    ]
    assert "Reviews (128)" in sources[0].text


def test_the_shop_page_is_left_out_when_it_says_nothing_about_reviews():
    marketing = padded("Nike Air Force 1 '07. The radiance lives on. Crafted for comfort.")
    sources = collect_sources(CORE, marketing, [hit(BLOG, "Blog", raw_content=BLOG_TEXT)])
    assert [s.url for s in sources] == [BLOG]
    assert sources[0].id == 1


def test_there_is_one_source_per_site_and_never_the_pasted_page_again():
    hits = [
        hit(ORIGIN_URL + "?utm_source=ads", "The pasted page again", raw_content=BLOG_TEXT),
        hit("https://www.nike.com/reviews/af1", "Same shop, another page", raw_content=BLOG_TEXT),
        hit(BLOG, "Blog", raw_content=BLOG_TEXT),
        hit("https://sneakerblog.example/second-post", "Same blog", raw_content=FORUM_TEXT),
        hit(FORUM, "Forum", raw_content=FORUM_TEXT),
    ]
    sources = collect_sources(CORE, SHOP_PAGE, hits)
    assert [s.url for s in sources] == [ORIGIN_URL, BLOG, FORUM]


def test_snippets_are_used_when_a_hit_has_no_page_text_but_too_short_text_is_not():
    hits = [hit(BLOG, "Blog", content=BLOG_TEXT), hit(FORUM, "Forum", content="Great shoe.")]
    assert [s.url for s in collect_sources(CORE, "", hits)] == [BLOG]


def test_the_number_of_sources_is_limited_and_text_is_clipped():
    hits = [hit(f"https://site{n}.example/r", f"Site {n}", raw_content="word " * 2000) for n in range(12)]
    sources = collect_sources(CORE, "", hits)
    assert len(sources) == limits.MAX_REVIEW_SOURCES
    assert all(len(s.text) <= limits.REVIEW_TEXT_CHARS for s in sources)


def test_the_search_asks_for_reviews_of_the_named_product():
    assert search_query(CORE) == "Nike Air Force 1 '07 Men's Shoes reviews"


def test_the_prompt_numbers_the_sources_and_demands_exact_quotes():
    prompt = build_prompt(CORE, SOURCES)
    assert "--- SOURCE 1 (web page) ---" in prompt and "--- SOURCE 2 (web page) ---" in prompt
    assert BLOG in prompt and "EXACTLY" in prompt


# --- checking what Gemini proposed ------------------------------------------------------------


def test_points_with_a_real_quote_are_kept_with_their_source():
    points = verify_points(GOOD_PROS, SOURCES)
    assert points == [
        ReviewPoint(text="Durable thick leather", quote="The leather is thick and lasts", source_url=BLOG),
        ReviewPoint(
            text="Comfortable once broken in", quote="very comfortable after the break in period", source_url=FORUM
        ),
    ]


def test_punctuation_and_case_do_not_matter_for_a_quote():
    quote = "honestly VERY comfortable after the break-in period, sizing is generous so go down half a size!"
    assert len(verify_points([point("Comfortable", quote, 2)], SOURCES)) == 1


def test_a_quote_with_one_small_slip_is_kept_because_nearly_all_word_pairs_are_on_the_page():
    quote = "Honestly very comfortable after the break in period, sizing is generous so you go down half a size"
    assert len(verify_points([point("Comfortable", quote, 2)], SOURCES)) == 1


def test_a_quote_assembled_from_words_scattered_over_the_page_is_dropped():
    quote = "leather thick sole stiff comfortable break scuffs easily clean generous sizing"
    assert verify_points([point("Everything", quote, 1), point("Everything", quote, 2)], SOURCES) == []


@pytest.mark.parametrize(
    "bad",
    [
        point("Waterproof", "keeps my feet dry in heavy rain and snow", 1),  # quote not on the page
        point("Durable", "The leather is thick and lasts", 2),  # real quote, but from the other source
        point("Durable", "The leather is thick and lasts", 99),  # a source that does not exist
        point("Nice", "Overall a classic", 1),  # too short to prove anything
        point("", "The leather is thick and lasts", 1),  # no claim
    ],
)
def test_invented_or_misplaced_or_empty_points_are_dropped(bad):
    assert verify_points([bad], SOURCES) == []


def test_a_point_that_repeats_an_earlier_one_is_dropped():
    proposals = [
        point("Durable thick leather", "The leather is thick and lasts", 1),
        point("Thick durable leather", "leather is thick and lasts, but the shoe", 1),
    ]
    assert len(verify_points(proposals, SOURCES)) == 1


def test_at_most_four_points_per_side_are_kept():
    many = [point(f"Point number {n}", "I wore the Air Force 1 for a year", 1) for n in range(10)]
    # the texts differ enough not to count as repeats, so only the cap can stop them
    assert len(verify_points(many, SOURCES)) == 4


def test_a_positive_score_with_a_pro_is_positive():
    pros = verify_points(GOOD_PROS, SOURCES)
    assert sentiment(0.6, pros, []) == ("positive", 0.6)


def test_a_negative_score_with_a_con_is_negative():
    cons = verify_points(GOOD_CONS, SOURCES)
    assert sentiment(-0.7, [], cons) == ("negative", -0.7)


def test_a_score_near_zero_is_mixed():
    pros, cons = verify_points(GOOD_PROS, SOURCES), verify_points(GOOD_CONS, SOURCES)
    assert sentiment(0.1, pros, cons) == ("mixed", 0.1)


def test_a_direction_without_a_verified_point_is_downgraded_to_mixed():
    cons = verify_points(GOOD_CONS, SOURCES)
    assert sentiment(0.9, [], cons) == ("mixed", 0.0)


def test_scores_outside_the_scale_are_clamped():
    assert sentiment(5.0, verify_points(GOOD_PROS, SOURCES), []) == ("positive", 1.0)


def test_the_panel_lists_verified_points_and_only_the_sources_that_were_cited():
    third = Source(3, "https://other.example/r", "Not cited", padded("x"), "web page")
    panel = verify_reviews([*SOURCES, third], extraction())
    assert panel.status == "ok"
    assert (panel.label, panel.score) == ("positive", 0.4)
    assert [p.text for p in panel.pros] == ["Durable thick leather", "Comfortable once broken in"]
    assert [p.text for p in panel.cons] == ["Runs big", "Scuffs easily"]
    assert [s.url for s in panel.sources] == [BLOG, FORUM]
    assert panel.summary.startswith("Buyers like the leather")


def test_the_models_summary_is_dropped_when_any_proposed_point_failed_the_check():
    invented = point("Very light", "this quote is not anywhere on the page", 1)
    panel = verify_reviews(SOURCES, extraction(pros=[*GOOD_PROS, invented]))
    assert [p.text for p in panel.pros] == ["Durable thick leather", "Comfortable once broken in"]
    assert panel.summary == "2 strengths and 2 drawbacks, quoted from 2 sources."  # not "Buyers like the leather ..."


def test_an_empty_summary_is_replaced_by_one_built_from_the_checked_points():
    panel = verify_reviews(SOURCES, extraction(summary="  "))
    assert panel.summary == "2 strengths and 2 drawbacks, quoted from 2 sources."


def test_the_built_summary_uses_singular_nouns_for_one():
    one_source = [Source(1, BLOG, "Air Force 1 review", BLOG_TEXT, "web page"), Source(2, FORUM, "AF1 after a year", FORUM_TEXT, "web page")]
    panel = verify_reviews(one_source, extraction(summary="", pros=[GOOD_PROS[0], GOOD_PROS[0]], cons=[GOOD_CONS[0]]))
    assert panel.summary == "1 strength and 1 drawback, quoted from 1 source."


def test_a_long_summary_is_cut_at_a_word_and_marked():
    panel = verify_reviews(SOURCES, extraction(summary="Buyers like the leather and the comfort. " * 20))
    assert len(panel.summary) <= 321
    assert panel.summary.endswith("…") and not panel.summary.endswith(" …")


def test_fewer_than_two_verified_points_gives_no_summary_at_all():
    panel = verify_reviews(SOURCES, extraction(pros=[GOOD_PROS[0]], cons=[point("Fake", "this quote is not anywhere on the page", 1)]))
    assert panel.status == "insufficient_data"
    assert (panel.summary, panel.label, panel.score, panel.pros, panel.cons) == (None, None, None, [], [])
    assert panel.message == NOT_ENOUGH


# --- the whole agent --------------------------------------------------------------------------


def make_search():
    return FakeSearch(
        results={"reviews": [hit(BLOG, "Air Force 1 review", raw_content=BLOG_TEXT), hit(FORUM, "AF1 after a year", raw_content=FORUM_TEXT)]}
    )


async def test_run_reviews_searches_with_page_text_and_returns_the_verified_summary():
    search, llm = make_search(), FakeLLM({"reviews": extraction()})
    panel = await run_reviews(CORE, "", search, llm)
    assert panel.status == "ok" and panel.label == "positive"
    assert len(panel.pros) == 2 and len(panel.cons) == 2
    assert search.searches == ["Nike Air Force 1 '07 Men's Shoes reviews"]
    assert search.raw_content_asked == [True]
    assert llm.tasks() == ["reviews"]
    assert BLOG in llm.calls[0]["prompt"] and FORUM in llm.calls[0]["prompt"]


async def test_run_reviews_reads_the_shop_page_too_when_it_has_reviews():
    llm = FakeLLM({"reviews": extraction()})
    await run_reviews(CORE, SHOP_PAGE, make_search(), llm)
    assert "--- SOURCE 1 (the shop's own product page) ---" in llm.calls[0]["prompt"]


async def test_run_reviews_does_not_call_gemini_with_fewer_than_two_sources():
    search = FakeSearch(results={"reviews": [hit(BLOG, "Blog", raw_content=BLOG_TEXT)]})
    llm = FakeLLM({"reviews": extraction()})
    panel = await run_reviews(CORE, "", search, llm)
    assert panel.status == "insufficient_data"
    assert llm.calls == []


async def test_run_reviews_reports_insufficient_data_when_every_quote_is_invented():
    invented = extraction(pros=[point("Great", "this sentence does not exist on any page", 1)], cons=[])
    panel = await run_reviews(CORE, "", make_search(), FakeLLM({"reviews": invented}))
    assert panel.status == "insufficient_data"


async def test_run_reviews_lets_service_errors_rise_for_the_orchestrator_to_report():
    search = FakeSearch(error=ExternalServiceError("tavily", "down"))
    with pytest.raises(ExternalServiceError):
        await run_reviews(CORE, "", search, FakeLLM({"reviews": extraction()}))
