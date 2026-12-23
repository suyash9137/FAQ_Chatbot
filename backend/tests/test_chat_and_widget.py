"""Widget config, chat session history, analytics, and widget script serving tests."""

from fastapi.testclient import TestClient


def test_widget_config_update_and_reflection(client: TestClient, admin_headers: dict[str, str]) -> None:
    update_res = client.put(
        "/api/v1/widget/config",
        headers=admin_headers,
        json={
            "bot_name": "Acme Help Desk",
            "welcome_message": "Welcome to Acme Support.",
            "fallback_message": "No verified FAQ matches that question yet.",
            "primary_color": "#1D4ED8",
            "position": "bottom-left",
            "launcher_label": "Ask Acme",
        },
    )
    assert update_res.status_code == 200
    pub = client.get("/api/v1/widget/config").json()
    assert pub["bot_name"] == "Acme Help Desk"
    assert pub["primary_color"] == "#1D4ED8"
    assert pub["position"] == "bottom-left"

    fallback_res = client.post("/api/v1/chat/messages", json={"message": "Tell me stock prices"})
    assert fallback_res.json()["answer"] == "No verified FAQ matches that question yet."


def test_chat_session_history_and_analytics_overview(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    first = client.post(
        "/api/v1/chat/messages",
        json={"message": "What are your business hours?", "channel": "widget"},
    ).json()
    session_id = first["session_id"]

    second = client.post(
        "/api/v1/chat/messages",
        json={"message": "Unrelated question xyz", "session_id": session_id, "channel": "widget"},
    ).json()
    assert second["session_id"] == session_id

    hist_res = client.get(f"/api/v1/chat/sessions/{session_id}")
    assert hist_res.status_code == 200
    hist = hist_res.json()
    assert hist["channel"] == "widget"
    assert len(hist["messages"]) == 4  # 2 user + 2 assistant

    overview = client.get("/api/v1/analytics/overview", headers=admin_headers).json()
    assert overview["total_faqs"] == 12
    assert overview["active_faqs"] == 12
    assert overview["total_sessions"] == 1
    assert overview["total_questions"] == 2
    assert overview["supported_answers"] == 1
    assert overview["fallback_answers"] == 1
    assert overview["match_rate"] == 0.5
    assert overview["avg_retrieval_ms"] is not None
    assert overview["avg_total_ms"] is not None
    assert len(overview["recent_activity"]) == 2
    assert len(overview["daily_volume"]) == 7


def test_widget_config_validation_rejects_bad_hex(client: TestClient, admin_headers: dict[str, str]) -> None:
    res = client.put(
        "/api/v1/widget/config",
        headers=admin_headers,
        json={
            "bot_name": "Bot",
            "welcome_message": "Hi",
            "fallback_message": "Fallback",
            "primary_color": "red",
            "position": "bottom-right",
            "launcher_label": "Help",
        },
    )
    assert res.status_code == 422
