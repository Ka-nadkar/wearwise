"""Reviews agent: what buyers say about the product, each point backed by a quote anyone can check.

Tavily finds pages that discuss the product and returns their text. Gemini reads them and proposes
strengths and weaknesses, each with a passage copied from one source. Plain code keeps a point only
when its passage really appears in the source it names, so every claim on screen traces back to a
page the user can open.
"""
from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from app import limits
from app.agents.common import product_name, system_prompt
from app.clients.base import LLMClient, SearchClient, SearchHit
from app.core.text import quote_supported, tokens
from app.core.urls import hostname, registered_domain, url_key
from app.llm_schemas import ReviewExtraction, ReviewPointProposal
from app.schemas import ProductCore, ReviewPoint, ReviewSource, ReviewsPanel, Sentiment

POSITIVE_AT = 0.25  # a score at or above this reads as positive
NEGATIVE_AT = -0.25  # a score at or below this reads as negative; in between is mixed
MIN_SOURCES = 2  # fewer pages than this is one voice, not a pattern
MIN_POINTS = 2  # a summary needs at least this many verified points
MAX_POINTS = 4  # per side
MIN_QUOTE_WORDS = 4  # shorter quotes prove nothing: "nice shoes" is on every page
MAX_POINT_CHARS = 90
MAX_QUOTE_CHARS = 300
MAX_SUMMARY_CHARS = 320
SEARCH_RESULTS = 8

SYSTEM = system_prompt(
    "You summarise what buyers and independent reviewers say about one fashion product, using only "
    "the sources you are given. Every strength and weakness you report must carry a short quote "
    "copied word for word from one source. Never invent or paraphrase a quote."
)

NOT_ENOUGH = "I could not find enough reviews of this exact product to summarise it honestly."

# Words that mark the start of a review section, in the languages shops are most likely to use.
_REVIEW_MARKER = re.compile(
    r"\b(?:reviews?|ratings?|rated|bewertung\w*|avis|rese[nñ]as?|opiniones|customers? (?:say|said))\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Source:
    """One page the opinions are read from. ``text`` is exactly what Gemini sees and quotes are checked against."""

    id: int
    url: str
    title: str
    text: str
    kind: str


def _clean(value: str | None, limit: int) -> str:
    return re.sub(r"\s+", " ", value or "").strip()[:limit]


def _shorten(text: str, limit: int) -> str:
    """Cut a long text at a word, not in the middle of one, and mark the cut."""
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def search_query(core: ProductCore) -> str:
    return f"{product_name(core)[:90]} reviews"


def review_excerpt(text: str, limit: int = limits.REVIEW_TEXT_CHARS) -> str:
    """The part of a long page most likely to hold opinions: from the first review heading onwards."""
    text = text.strip()
    if len(text) <= limit:
        return text
    marker = _REVIEW_MARKER.search(text)
    start = max(0, marker.start() - 80) if marker else 0
    return text[start : start + limit]


def collect_sources(core: ProductCore, page_text: str, hits: Iterable[SearchHit]) -> list[Source]:
    """Choose the pages to read: the shop page if it shows reviews, then one page per other site."""
    sources: list[Source] = []
    seen_domains: set[str] = set()

    # The pasted page only counts when it talks about reviews at all; otherwise it is marketing copy.
    excerpt = review_excerpt(page_text) if _REVIEW_MARKER.search(page_text) else ""
    if len(excerpt) >= limits.MIN_PAGE_CHARS:
        sources.append(Source(1, core.url, core.title, excerpt, "the shop's own product page"))
        seen_domains.add(registered_domain(hostname(core.url)))

    origin_key = url_key(core.url)
    for hit in hits:
        if len(sources) == limits.MAX_REVIEW_SOURCES:
            break
        domain = registered_domain(hostname(hit.url))
        if not domain or domain in seen_domains or url_key(hit.url) == origin_key:
            continue
        text = (hit.raw_content or hit.content or "")[: limits.REVIEW_TEXT_CHARS].strip()
        if len(text) < limits.MIN_PAGE_CHARS:
            continue
        seen_domains.add(domain)
        sources.append(Source(len(sources) + 1, hit.url, hit.title, text, "web page"))
    return sources


def build_prompt(core: ProductCore, sources: Sequence[Source]) -> str:
    blocks = "\n\n".join(
        f"--- SOURCE {s.id} ({s.kind}) ---\nURL: {s.url}\nTitle: {s.title}\n{s.text}" for s in sources
    )
    return f"""Product: {product_name(core)}

Below are {len(sources)} sources: review sites, forum threads, blog posts, or a shop page that may hold customer reviews. Fill in the schema using only what they say about THIS product.
- sentiment_score: from -1 (very negative) to 1 (very positive), how buyers and reviewers feel about this product. 0 means mixed or unclear.
- pros: up to {MAX_POINTS} strengths that buyers or reviewers mention. cons: up to {MAX_POINTS} weaknesses or complaints.
- For each pro and con give text (at most 10 words), quote ({MIN_QUOTE_WORDS} to 30 words copied EXACTLY, word for word, from one source) and source_id (the number of that source). A quote shorter than {MIN_QUOTE_WORDS} words is thrown away, so copy a whole phrase or sentence, not a fragment.
- summary: at most two sentences that restate only the pros and cons you listed.
- Use opinions of buyers or independent reviewers only. Ignore the shop's or the brand's own marketing copy, and opinions about other products.
- Draw on several sources where they have something to say, and prefer a point that more than one source makes.
- When the sources hold no real opinions, return empty lists and a sentiment_score of 0.

{blocks}"""


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" + ("" if number == 1 else "s")


def _similar(a: set[str], b: set[str]) -> bool:
    return len(a | b) > 0 and len(a & b) / len(a | b) >= 0.7


def verify_points(proposals: Iterable[ReviewPointProposal], sources: Sequence[Source]) -> list[ReviewPoint]:
    """Keep the points whose quote really comes from the source they name."""
    by_id = {source.id: source for source in sources}
    points: list[ReviewPoint] = []
    seen: list[set[str]] = []
    for proposal in proposals:
        source = by_id.get(proposal.source_id)
        text = _clean(proposal.text, MAX_POINT_CHARS)
        quote = _clean(proposal.quote, MAX_QUOTE_CHARS)
        if source is None or not text or len(quote.split()) < MIN_QUOTE_WORDS:
            continue
        if not quote_supported(quote, source.text):
            continue  # a quote that is not on the page is an invention, whatever it says
        words = tokens(text)
        if any(_similar(words, earlier) for earlier in seen):
            continue
        seen.append(words)
        points.append(ReviewPoint(text=text, quote=quote, source_url=source.url))
        if len(points) == MAX_POINTS:
            break
    return points


def sentiment(score: float, pros: Sequence[ReviewPoint], cons: Sequence[ReviewPoint]) -> tuple[Sentiment, float]:
    """The label and score to show. A direction counts only when a verified point backs it up."""
    score = max(-1.0, min(1.0, score))
    if score >= POSITIVE_AT and pros:
        return "positive", round(score, 2)
    if score <= NEGATIVE_AT and cons:
        return "negative", round(score, 2)
    if not NEGATIVE_AT < score < POSITIVE_AT:
        score = 0.0  # the AI leaned one way but no checked quote agrees, so say "mixed", not more
    return "mixed", round(score, 2)


def verify_reviews(sources: Sequence[Source], extraction: ReviewExtraction) -> ReviewsPanel:
    """Build the panel from the verified points only. Too few points means no summary at all.

    The model's own summary is prose that code cannot check, so it is shown only when every point
    the model proposed was verified. When some were dropped it may still be describing them, and
    the panel says only what was checked: how many points, from how many sources.
    """
    pros = verify_points(extraction.pros, sources)
    cons = verify_points(extraction.cons, sources)
    if len(pros) + len(cons) < MIN_POINTS:
        return ReviewsPanel(status="insufficient_data", message=NOT_ENOUGH)
    label, score = sentiment(extraction.sentiment_score, pros, cons)
    cited = {point.source_url for point in (*pros, *cons)}
    used = [ReviewSource(title=source.title[:160] or hostname(source.url), url=source.url) for source in sources if source.url in cited]
    everything_checked = len(pros) + len(cons) == len(extraction.pros) + len(extraction.cons)
    summary = (_shorten(_clean(extraction.summary, 10_000), MAX_SUMMARY_CHARS) if everything_checked else "") or (
        f"{_count(len(pros), 'strength')} and {_count(len(cons), 'drawback')}, quoted from {_count(len(used), 'source')}."
    )
    return ReviewsPanel(status="ok", label=label, score=score, summary=summary, pros=pros, cons=cons, sources=used)


async def run_reviews(core: ProductCore, page_text: str, search: SearchClient, llm: LLMClient) -> ReviewsPanel:
    """Find pages with opinions about the product and summarise what can be quoted."""
    hits = await search.search(search_query(core), max_results=SEARCH_RESULTS, include_raw_content=True)
    sources = collect_sources(core, page_text, hits)
    if len(sources) < MIN_SOURCES:
        return ReviewsPanel(status="insufficient_data", message=NOT_ENOUGH)
    answer = await llm.generate(
        task="reviews", subject=core.url, system=SYSTEM, prompt=build_prompt(core, sources), schema=ReviewExtraction
    )
    return verify_reviews(sources, answer)
