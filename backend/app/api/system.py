"""Endpoints about the app itself: is it up, and how is it set up."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.agents.resolver import ResolveError, verify_extraction
from app.clients.recorded import Fixtures, SampleProduct
from app.llm_schemas import ProductExtraction
from app.schemas import ConfigResponse, SampleLink

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    """Liveness check. Also says which mode the app runs in."""
    return {"status": "ok", "mode": request.app.state.settings.mode}


def sample_link(fixtures: Fixtures, sample: SampleProduct) -> SampleLink:
    """One example product, with the facts its tile shows: photo, brand, name, shop and price.

    The facts are not typed in by hand. The recorded page and the recorded answer go through the
    same verification as a real analysis, so a tile never shows more than an analysis of that link
    would: no price the page does not carry, no photo that is only the shop's menu banner.
    """
    link = SampleLink(slug=sample.slug, label=sample.label, url=sample.url)
    page = fixtures.page(sample.url)
    answer = fixtures.answer("resolve", sample.url)
    if page is None or answer is None:
        return link
    try:
        product = verify_extraction(sample.url, ProductExtraction.model_validate(answer), page.text, page.images)
    except (ResolveError, ValueError):  # a recording that does not verify still works as a plain link
        return link
    return link.model_copy(
        update={
            "brand": product.brand,
            "title": product.title,
            "retailer": product.retailer,
            "price": product.price if product.price_verified else None,
            "currency": product.currency if product.price_verified else None,
            "image_url": product.image_url,
        }
    )


@router.get("/config")
def config(request: Request) -> ConfigResponse:
    """Everything the page needs before the first analysis: the mode and the one-click example products."""
    settings = request.app.state.settings
    return ConfigResponse(mode=settings.mode, cache_ttl_seconds=settings.cache_ttl_seconds, samples=request.app.state.samples)
