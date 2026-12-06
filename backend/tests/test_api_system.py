"""Tests for the app factory and the system endpoints."""
import json

from fastapi.testclient import TestClient

from tests.scenario import URL


def test_health_reports_that_the_app_is_up_and_its_mode(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "mode": "demo"}


def test_config_lists_the_sample_products_found_in_the_recordings(make_app, tmp_path):
    recordings = tmp_path / "recordings"
    recordings.mkdir()
    recording = {"slug": "af1", "label": "Nike Air Force 1", "url": URL, "recorded_on": "2026-12-01", "extract": {}, "search": {}, "llm": {}}
    (recordings / "af1.json").write_text(json.dumps(recording), encoding="utf-8")
    with TestClient(make_app(fixtures_dir=recordings)) as client:
        body = client.get("/api/config").json()
    plain = {"brand": None, "title": None, "retailer": None, "price": None, "currency": None, "image_url": None}
    assert body == {  # nothing recorded to verify, so the example is only a link
        "mode": "demo",
        "cache_ttl_seconds": 900,
        "samples": [{"slug": "af1", "label": "Nike Air Force 1", "url": URL, **plain}],
    }


def test_config_without_recordings_has_no_samples(client):
    assert client.get("/api/config").json()["samples"] == []


def test_the_api_documentation_is_served_under_api(client):
    assert client.get("/api/docs").status_code == 200
    assert "/api/health" in client.get("/api/openapi.json").json()["paths"]


def test_the_built_interface_is_served_at_the_root_and_the_api_still_works(make_app, tmp_path):
    ui = tmp_path / "ui"
    ui.mkdir()
    (ui / "index.html").write_text("<h1>Wearwise</h1>", encoding="utf-8")
    with TestClient(make_app(static_dir=ui)) as client:
        assert "<h1>Wearwise</h1>" in client.get("/").text
        assert client.get("/api/health").json()["status"] == "ok"


def test_without_a_built_interface_the_root_says_where_the_documentation_is(client):
    body = client.get("/").json()
    assert body["docs"] == "/api/docs"
