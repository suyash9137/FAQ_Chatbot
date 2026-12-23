"""Health endpoint and PostgreSQL migration/schema verification tests."""

from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.database import engine


def test_liveness_health_endpoint_ok(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert "timestamp" in body
    assert set(body.keys()) == {"status", "timestamp"}


def test_health_endpoint_ok(client: TestClient) -> None:
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert "timestamp" in body
    assert "X-Request-ID" in res.headers
    assert "X-Process-Time-Ms" in res.headers


def test_postgresql_schema_tables_exist() -> None:
    assert engine.dialect.name == "postgresql"
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {"faqs", "bot_config", "chat_sessions", "chat_messages"}.issubset(tables)

    faq_indexes = {idx["name"] for idx in inspector.get_indexes("faqs")}
    assert "uq_faqs_bot_published_norm_q" in faq_indexes
    assert "ix_faqs_fts" in faq_indexes
    assert "ix_faqs_normalized_question" in faq_indexes
    assert {"organizations", "users", "memberships", "chatbots", "knowledge_sources", "knowledge_chunks", "knowledge_revisions", "support_handoffs", "api_keys", "webhooks", "audit_logs"}.issubset(tables)
