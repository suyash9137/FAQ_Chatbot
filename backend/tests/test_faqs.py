"""FAQ CRUD, filtering, and validation tests."""

from fastapi.testclient import TestClient


def test_faq_crud_lifecycle(client: TestClient, admin_headers: dict[str, str]) -> None:
    # Create
    create_res = client.post(
        "/api/v1/faqs",
        headers=admin_headers,
        json={
            "question": "Do you provide SOC 2 reports?",
            "answer": "Yes, our current SOC 2 Type II report is available under NDA from security@citefaq.example.",
            "category": "Security & Privacy",
            "keywords": ["soc2", "compliance", "audit report"],
            "is_active": True,
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    faq_id = created["id"]
    assert created["normalized_question"] == "do you provide soc 2 reports"

    # Duplicate active normalized question -> 409 Conflict
    dup_res = client.post(
        "/api/v1/faqs",
        headers=admin_headers,
        json={
            "question": "do you provide soc 2 reports?!",
            "answer": "Duplicate attempt",
            "category": "Security & Privacy",
        },
    )
    assert dup_res.status_code == 409
    assert dup_res.json()["error"]["code"] == "conflict"

    # Read + Search/Filter
    list_res = client.get(
        "/api/v1/faqs",
        headers=admin_headers,
        params={"search": "SOC 2", "category": "Security & Privacy", "is_active": "true"},
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    assert list_res.json()["items"][0]["id"] == faq_id

    # Update
    patch_res = client.patch(
        f"/api/v1/faqs/{faq_id}",
        headers=admin_headers,
        json={"answer": "Updated SOC 2 Type II report instructions.", "is_active": False},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["is_active"] is False

    # Inactive FAQ should not be returned by chat retrieval
    chat_res = client.post(
        "/api/v1/chat/messages",
        json={"message": "Do you provide SOC 2 reports?", "channel": "api"},
    )
    assert chat_res.status_code == 200
    assert chat_res.json()["is_fallback"] is True
    assert chat_res.json()["matched_faq"] is None

    # Delete
    del_res = client.delete(f"/api/v1/faqs/{faq_id}", headers=admin_headers)
    assert del_res.status_code == 204
    get_res = client.get(f"/api/v1/faqs/{faq_id}", headers=admin_headers)
    assert get_res.status_code == 404


def test_faq_validation_errors(client: TestClient, admin_headers: dict[str, str]) -> None:
    res = client.post(
        "/api/v1/faqs",
        headers=admin_headers,
        json={"question": "  ", "answer": "", "category": "General"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "validation_error"
    assert res.json()["request_id"]
