"""Pytest fixtures backed by real PostgreSQL."""

import os
import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("ADMIN_API_KEY", "test-admin-key")
os.environ.setdefault("ENABLE_LEGACY_ADMIN_KEY", "true")
os.environ.setdefault("ENABLE_DEV_RESET_PREVIEW", "true")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://citefaq:citefaq_dev@127.0.0.1:5432/citefaq",
)

from app.config import get_settings  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.security import rate_limiter  # noqa: E402
from app.seed import seed_database  # noqa: E402

get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def verify_postgres_available() -> None:
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        pytest.fail(
            f"PostgreSQL is required for tests and could not be reached at {get_settings().database_url}: {exc}"
        )


@pytest.fixture(autouse=True)
def reset_state() -> Generator[None, None, None]:
    rate_limiter.reset()
    with SessionLocal() as db:
        db.execute(
            text(
                """
                TRUNCATE TABLE
                    audit_logs, api_usage_events, webhook_deliveries, webhooks, api_keys,
                    support_handoffs, message_feedback, chat_messages, chat_sessions,
                    knowledge_revisions, knowledge_chunks, knowledge_sources, faqs,
                    chatbots, password_reset_tokens, auth_sessions, memberships,
                    users, organizations, bot_config
                RESTART IDENTITY CASCADE
                """
            )
        )
        db.commit()
        seed_database(db)
    yield
    rate_limiter.reset()


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture()
def admin_headers() -> dict[str, str]:
    return {"X-Admin-Key": get_settings().admin_api_key}
