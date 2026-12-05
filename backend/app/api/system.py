"""Endpoints about the app itself: is it up, and how is it set up."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.schemas import ConfigResponse, SampleLink

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(request: Request) -> dict[str, str]:
    """Liveness check. Also says which mode the app runs in."""
    return {"status": "ok", "mode": request.app.state.settings.mode}


@router.get("/config")
def config(request: Request) -> ConfigResponse:
    """Everything the page needs before the first analysis: the mode and the one-click example products."""
    settings = request.app.state.settings
    samples = [SampleLink(slug=s.slug, label=s.label, url=s.url) for s in request.app.state.fixtures.samples]
    return ConfigResponse(mode=settings.mode, cache_ttl_seconds=settings.cache_ttl_seconds, samples=samples)
