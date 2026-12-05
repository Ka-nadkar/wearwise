"""Record the live pipeline for one product, so that demo mode can replay it later.

Run it from the repository root with real keys in ``.env``::

    python backend/scripts/record_fixtures.py --slug nike-air-force-1 \\
        --label "Nike Air Force 1 '07" --url "https://www.nike.com/..."

It runs the real agents against Tavily and Gemini and saves every external response in
``backend/app/fixtures/<slug>.json``. Replaying that file through the same agents gives the same
answer with no keys and no network. ``--dry-run`` prints what was found and saves nothing, which is
how a candidate product is tried out before it is recorded.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so that "import app" works from anywhere

from app import orchestrator  # noqa: E402
from app.clients.factory import build_clients  # noqa: E402
from app.clients.recorded import RecordingLLMClient, RecordingSearchClient, build_recording  # noqa: E402
from app.config import APP_DIR, load_settings  # noqa: E402
from app.core.urls import normalize_url  # noqa: E402
from app.events import Event, FatalEvent, PricesEvent, ProductEvent, ReviewsEvent, SpecsEvent  # noqa: E402

DEFAULT_OUT = APP_DIR / "fixtures"


def describe(events: list[Event]) -> str:
    """A short report of what the pipeline found, for the person who is about to record it."""
    lines: list[str] = []
    for event in events:
        if isinstance(event, FatalEvent):
            lines.append(f"FATAL    {event.message}")
        elif isinstance(event, ProductEvent):
            p = event.product
            price = f"{p.price} {p.currency} ({'verified' if p.price_verified else 'not verified'})" if p.price else "no price"
            lines.append(f"PRODUCT  {p.title} | brand {p.brand} | colour {p.color} | sku {p.sku} | {price} | image {bool(p.image_url)}")
        elif isinstance(event, PricesEvent):
            panel = event.panel
            lines.append(f"PRICES   {panel.status} | origin {panel.origin_price} | savings {panel.savings} | {panel.message or ''}")
            for offer in panel.offers:
                lines.append(f"   {offer.level:9} {offer.confidence:.2f} {offer.price} {offer.currency} {offer.retailer} | {'; '.join(offer.reasons)}")
        elif isinstance(event, ReviewsEvent):
            panel = event.panel
            lines.append(f"REVIEWS  {panel.status} | {panel.label} {panel.score} | {panel.summary or panel.message or ''}")
            for sign, points in (("+", panel.pros), ("-", panel.cons)):
                for point in points:
                    lines.append(f"   {sign} {point.text} | \"{point.quote}\" | {urlsplit(point.source_url).hostname}")
        elif isinstance(event, SpecsEvent):
            panel = event.panel
            lines.append(
                f"SPECS    {panel.status} | materials {panel.materials} | sizes {panel.sizes} | care {panel.care} "
                f"| fit {panel.fit} | origin {panel.origin} | features {panel.features} {panel.message or ''}"
            )
    return "\n".join(lines)


def problems(events: list[Event]) -> list[str]:
    """Reasons not to save the recording: the product was not found, or a panel failed."""
    found = []
    for event in events:
        if isinstance(event, FatalEvent):
            found.append(f"the link could not be analysed: {event.message}")
        elif isinstance(event, (PricesEvent, ReviewsEvent, SpecsEvent)) and event.panel.status == "error":
            found.append(f"the {event.type} panel failed: {event.panel.message}")
    return found


async def record(url: str, slug: str, label: str, out_dir: Path, dry_run: bool) -> int:
    settings = load_settings()
    if settings.mode != "live":
        print("Recording needs real keys. Put TAVILY_API_KEY and GEMINI_API_KEY in .env, and leave WEARWISE_MODE as auto or live.")
        return 2
    url = normalize_url(url)
    live_search, live_llm = build_clients(settings)
    search = RecordingSearchClient(live_search, origin_url=url)
    llm = RecordingLLMClient(live_llm)

    events = [event async for event in orchestrator.analyze(url, search=search, llm=llm, mode="live")]
    print(describe(events))

    failures = problems(events)
    for failure in failures:
        print(f"\nNOT SAVED: {failure}")
    if failures:
        return 1
    for event in events:
        if isinstance(event, (PricesEvent, ReviewsEvent, SpecsEvent)) and event.panel.status != "ok":
            print(f"\nNOTE: the {event.type} panel has no data. A demo product should show all three panels.")
    if dry_run:
        print("\nDry run: nothing saved.")
        return 0

    recording = build_recording(slug=slug, label=label, url=url, recorded_on=date.today().isoformat(), search=search, llm=llm)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{slug}.json"
    with path.open("w", encoding="utf-8", newline="\n") as handle:  # LF on every system, like the other files
        handle.write(json.dumps(recording, ensure_ascii=False, indent=1) + "\n")
    print(f"\nSaved {path} ({path.stat().st_size / 1024:.0f} KB)")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # product names are not always ASCII
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--url", required=True, help="the product page to record")
    parser.add_argument("--slug", default="sample", help="file name of the recording, e.g. nike-air-force-1")
    parser.add_argument("--label", default="Sample product", help="the name shown on the example button")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="folder to save into (default: backend/app/fixtures)")
    parser.add_argument("--dry-run", action="store_true", help="show what was found, save nothing")
    args = parser.parse_args()
    return asyncio.run(record(args.url, args.slug, args.label, args.out, args.dry_run))


if __name__ == "__main__":
    raise SystemExit(main())
