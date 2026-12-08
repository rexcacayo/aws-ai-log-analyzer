"""HTTP contract tests when the optional web dependencies are installed."""

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient

from ai_log_analyzer.web.server import create_app

HEADERS = {"Authorization": f"Bearer {'a' * 40}"}


def test_http_demo_report_and_access_controls(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_LOG_ANALYZER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AI_LOG_ANALYZER_WEB_MODE", "demo")
    monkeypatch.delenv("AI_LOG_ANALYZER_OPERATOR_TOKEN", raising=False)
    client = TestClient(create_app())
    assert client.get("/api/health").json() == {
        "status": "ok",
        "mode": "demo",
        "operator_token_required": False,
    }
    assert client.get("/api/targets").status_code == 401
    assert client.get("/api/targets", headers=HEADERS).json()[0]["id"] == "demo-api"
    assert client.get("/api/usage", headers=HEADERS).json()["daily_reservations"] == 0
    payload = {
        "target_ids": ["demo-api", "demo-db"],
        "question": "What happened?",
        "start_time": "2026-01-01T00:00:00Z",
        "end_time": "2026-01-01T00:15:00Z",
    }
    created = client.post("/api/investigations", headers=HEADERS, json=payload)
    assert created.status_code == 201
    assert created.headers["Cache-Control"] == "no-store"
    report_id = created.json()["id"]
    assert created.json()["result"]["simulated"]
    assert (
        client.get("/api/investigations", headers=HEADERS).json()[0]["id"] == report_id
    )
    assert (
        client.get(f"/api/investigations/{report_id}", headers=HEADERS).status_code
        == 200
    )
    other = {"Authorization": f"Bearer {'b' * 40}"}
    assert (
        client.get(f"/api/investigations/{report_id}", headers=other).status_code == 404
    )
    assert (
        client.post("/api/investigations", headers=HEADERS, json={}).status_code == 422
    )
    payload["target_ids"] = ["forbidden"]
    assert (
        client.post("/api/investigations", headers=HEADERS, json=payload).status_code
        == 403
    )
