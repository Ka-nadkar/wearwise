import json
from datetime import datetime, timezone

from app.events import FatalEvent, ProductEvent, events_for
from app.schemas import AnalysisResult, PricesPanel, ProductCore, ReviewsPanel, SpecsPanel


def result() -> AnalysisResult:
    return AnalysisResult(
        product=ProductCore(url="https://shop.example/p", retailer="shop.example", title="Straße café\nshirt"),
        prices=PricesPanel(status="insufficient_data"),
        reviews=ReviewsPanel(status="insufficient_data"),
        specs=SpecsPanel(status="insufficient_data"),
        analyzed_at=datetime(2026, 12, 5, 9, 30, tzinfo=timezone.utc),
        mode="demo",
    )


def test_a_finished_analysis_replays_in_the_order_the_browser_expects():
    events = events_for(result())
    assert [event.type for event in events] == ["meta", "product", "prices", "reviews", "specs", "done"]
    assert events[0].cached is False
    assert events[-1].analyzed_at == datetime(2026, 12, 5, 9, 30, tzinfo=timezone.utc)


def test_a_replay_says_that_it_came_from_the_cache():
    assert events_for(result(), cached=True)[0].cached is True


def test_an_event_is_exactly_one_line_of_json_even_when_a_value_has_a_line_break():
    line = ProductEvent(product=result().product).to_line()
    assert line.endswith("\n") and "\n" not in line[:-1]
    payload = json.loads(line)
    assert payload["type"] == "product"
    assert payload["product"]["title"] == "Straße café\nshirt"  # the break is escaped, then restored by the parser


def test_the_event_type_is_a_fixed_word_for_the_browser_to_switch_on():
    assert json.loads(FatalEvent(message="No.").to_line()) == {"type": "fatal", "message": "No."}
