from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_ok():
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["api_version"] == "0.1.0"
    assert payload["facility"]


def test_search_returns_results():
    response = client.get("/search")
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 2
    assert len(payload["results"]) == 2


def test_search_seguid_and_technique_filter():
    response = client.get(
        "/search",
        params={
            "seguid": "abc123def456, 789ghi012jkl",
            "technique": "cryo-ET",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["results"][0]["technique"] == "cryo-ET"


def test_search_date_range_no_results():
    response = client.get(
        "/search",
        params={
            "creation_date_start": "2026-01-01T00:00:00Z",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 0
    assert payload["results"] == []


def test_search_invalid_technique():
    response = client.get("/search", params={"technique": "cryo-maybe"})
    assert response.status_code == 400
    payload = response.json()
    assert payload["error"] == "Bad Request"
