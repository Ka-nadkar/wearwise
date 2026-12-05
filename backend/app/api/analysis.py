"""The endpoint that analyses a link and streams the answer panel by panel."""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.events import FatalEvent
from app.orchestrator import FAILED
from app.repository import Watchlist
from app.schemas import AnalyzeRequest

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["analysis"])

NDJSON = "application/x-ndjson"


@router.post(
    "/analyze",
    response_class=StreamingResponse,
    responses={200: {"description": "A stream of JSON events, one per line.", "content": {NDJSON: {}}}},
)
async def analyze(body: AnalyzeRequest, request: Request) -> StreamingResponse:
    """Analyse a product link and stream the answer as newline-delimited JSON (NDJSON).

    Every line is one event with a ``type``:

    * ``meta``: the normalised link, the mode, and whether the answer came from the cache;
    * ``product``: the product that was identified;
    * ``prices``, ``reviews``, ``specs``: one panel each, sent as soon as it is ready, so their
      order varies;
    * ``fatal``: the link could not be analysed at all, with a message to show;
    * ``done``: the last event of a successful stream.

    Offers the user rejected for this product are left out of the prices.
    """
    service = request.app.state.service
    with Session(request.app.state.engine) as session:
        rejected = Watchlist(session).rejected_urls(body.url)

    async def lines() -> AsyncIterator[str]:
        try:
            async for event in service.analyze(body.url, fresh=body.fresh, exclude_urls=rejected):
                yield event.to_line()
        except Exception:
            # The response has started, so an error page is no longer possible. Say so in the stream.
            logger.exception("The analysis stream failed")
            yield FatalEvent(message=FAILED).to_line()

    return StreamingResponse(lines(), media_type=NDJSON, headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})
