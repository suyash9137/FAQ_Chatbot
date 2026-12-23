"""Security boundaries, XSS safety contract, and retrieval/API latency tests."""

import time

from fastapi.testclient import TestClient

from app.config import get_settings
from app.database import SessionLocal
from app.services.faq_service import list_active_faqs
from app.services.retrieval_service import default_retriever


def test_admin_endpoints_require_valid_key(client: TestClient) -> None:
    protected = [
        ("GET", "/api/v1/admin/verify"),
        ("GET", "/api/v1/faqs"),
        ("POST", "/api/v1/faqs"),
        ("PUT", "/api/v1/widget/config"),
        ("GET", "/api/v1/analytics/overview"),
    ]
    for method, path in protected:
        res_missing = client.request(method, path)
        assert res_missing.status_code == 401, f"Expected 401 without key for {method} {path}"
        res_wrong = client.request(method, path, headers={"X-Admin-Key": "wrong-key"})
        assert res_wrong.status_code == 401, f"Expected 401 with bad key for {method} {path}"

    res_ok = client.get("/api/v1/admin/verify", headers={"X-Admin-Key": get_settings().admin_api_key})
    assert res_ok.status_code == 200
    assert res_ok.json()["authenticated"] is True


def test_rate_limit_enforced_on_chat(client: TestClient) -> None:
    limit = get_settings().rate_limit_chat_per_min
    for _ in range(limit):
        res = client.post("/api/v1/chat/messages", json={"message": "hours"})
        assert res.status_code == 200
    limited = client.post("/api/v1/chat/messages", json={"message": "hours"})
    assert limited.status_code == 429
    assert "Retry-After" in limited.headers
    assert limited.json()["error"]["code"] == "rate_limit_exceeded"


def test_retrieval_and_api_latency_budget(client: TestClient) -> None:
    with SessionLocal() as db:
        active_faqs = list_active_faqs(db)
        start = time.perf_counter()
        for _ in range(100):
            res = default_retriever.retrieve("Can I get my money back?", active_faqs)
            assert res.matched is True
        avg_ms = ((time.perf_counter() - start) * 1000.0) / 100.0
        assert avg_ms < 10.0, f"Retrieval too slow: {avg_ms:.3f} ms avg"

    api_res = client.post("/api/v1/chat/messages", json={"message": "What is your refund policy?"})
    assert api_res.status_code == 200
    metrics = api_res.json()["metrics"]
    assert metrics["retrieval_ms"] < 25.0
    assert metrics["total_ms"] < 250.0


def test_script_tag_xss_payload_stored_safely_and_unmatched(client: TestClient) -> None:
    xss = "<script>alert('xss')</script>"
    res = client.post("/api/v1/chat/messages", json={"message": xss, "channel": "widget"})
    assert res.status_code == 200
    body = res.json()
    assert body["is_fallback"] is True
    assert "<script>" not in body["answer"]
