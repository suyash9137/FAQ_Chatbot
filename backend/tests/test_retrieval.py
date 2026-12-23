"""Strict deterministic retrieval, fallback, ambiguity, and verification integrity tests."""

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import ChatMessage, FAQ
from app.services.retrieval_service import RetrievalResult, default_retriever
from app.services.verification_service import verify_and_resolve
from sqlalchemy import select


def test_exact_and_keyword_matching_returns_verbatim_answers(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    faqs = client.get("/api/v1/faqs", headers=admin_headers).json()["items"]
    by_q = {f["question"]: f for f in faqs}

    # Exact match (normalized punctuation & case)
    exact_res = client.post(
        "/api/v1/chat/messages",
        json={"message": "what is your refund policy", "channel": "playground"},
    )
    assert exact_res.status_code == 200
    body = exact_res.json()
    refund_faq = by_q["What is your refund policy?"]
    assert body["supported"] is True
    assert body["is_fallback"] is False
    assert body["match_type"] == "exact"
    assert body["match_score"] == 1.0
    assert body["matched_faq"]["id"] == refund_faq["id"]
    assert body["answer"] == refund_faq["answer"]
    assert body["metrics"]["retrieval_ms"] >= 0.0
    assert body["metrics"]["total_ms"] >= 0.0

    # Keyword match
    kw_res = client.post(
        "/api/v1/chat/messages",
        json={"message": "Can I get my money back?", "channel": "widget"},
    )
    assert kw_res.status_code == 200
    kw_body = kw_res.json()
    assert kw_body["supported"] is True
    assert kw_body["match_type"] == "keyword"
    assert kw_body["matched_faq"]["id"] == refund_faq["id"]
    assert kw_body["answer"] == refund_faq["answer"]

    # Single-token exact keyword match
    open_res = client.post(
        "/api/v1/chat/messages",
        json={"message": "When are you open?", "channel": "widget"},
    )
    assert open_res.status_code == 200
    open_body = open_res.json()
    hours_faq = by_q["What are your business hours?"]
    assert open_body["supported"] is True
    assert open_body["matched_faq"]["id"] == hours_faq["id"]
    assert open_body["answer"] == hours_faq["answer"]


def test_unsupported_and_partial_questions_return_fixed_fallback(client: TestClient) -> None:
    cfg = client.get("/api/v1/widget/config").json()
    fallback_text = cfg["fallback_message"]

    unsupported_queries = [
        "What is the weather in Tokyo tomorrow?",
        "Who won the World Cup in 1998?",
        "Do you offer refunds for broken Mars rocks?",
        "Write me a poem about software engineering.",
        "???",
        "cancel refund",
    ]
    for query in unsupported_queries:
        res = client.post("/api/v1/chat/messages", json={"message": query, "channel": "api"})
        assert res.status_code == 200, f"Failed for {query}"
        body = res.json()
        assert body["supported"] is False, f"Unexpectedly matched: {query} -> {body}"
        assert body["is_fallback"] is True
        assert body["match_type"] == "fallback"
        assert body["matched_faq"] is None
        assert body["answer"] == fallback_text


def test_ambiguous_keyword_triggers_fallback(client: TestClient, admin_headers: dict[str, str]) -> None:
    cfg = client.get("/api/v1/widget/config").json()
    client.post(
        "/api/v1/faqs",
        headers=admin_headers,
        json={
            "question": "How do enterprise invoice terms work?",
            "answer": "Enterprise invoices are Net 30.",
            "category": "Billing",
            "keywords": ["billing terms", "enterprise", "invoice"],
        },
    )
    client.post(
        "/api/v1/faqs",
        headers=admin_headers,
        json={
            "question": "How do startup invoice terms work?",
            "answer": "Startup invoices are due on receipt.",
            "category": "Billing",
            "keywords": ["billing terms", "startup", "invoice"],
        },
    )
    res = client.post("/api/v1/chat/messages", json={"message": "invoice", "channel": "api"})
    body = res.json()
    assert body["is_fallback"] is True
    assert body["fallback_reason"] == "ambiguous"
    assert body["matched_faq"] is None
    assert body["answer"] == cfg["fallback_message"]


def test_verification_gate_rejects_modified_or_missing_answer() -> None:
    with SessionLocal() as db:
        faq = db.execute(select(FAQ).limit(1)).scalar_one()
        result = RetrievalResult(True, "faq", faq.id, faq.id, "exact", 1.0)
        tampered = verify_and_resolve(db, result, "FIXED FALLBACK", candidate_answer="Invented answer")
        assert tampered.supported is False
        assert tampered.is_fallback is True
        assert tampered.matched_faq is None
        assert tampered.answer == "FIXED FALLBACK"
        assert tampered.fallback_reason == "verification_failed"

        # Every persisted non-fallback answer matches stored FAQ verbatim.
        ok = verify_and_resolve(db, result, "FIXED FALLBACK")
        assert ok.supported is True
        assert ok.answer == faq.answer


def test_persisted_supported_messages_reference_valid_faqs(client: TestClient) -> None:
    client.post("/api/v1/chat/messages", json={"message": "Do you offer a free trial?"})
    client.post("/api/v1/chat/messages", json={"message": "How do I track my order?"})
    client.post("/api/v1/chat/messages", json={"message": "Tell me a joke"})

    with SessionLocal() as db:
        messages = list(
            db.execute(select(ChatMessage).where(ChatMessage.role == "assistant")).scalars().all()
        )
        assert len(messages) == 3
        for msg in messages:
            if not msg.is_fallback:
                assert msg.matched_faq_id is not None
                faq = db.get(FAQ, msg.matched_faq_id)
                assert faq is not None
                assert msg.content == faq.answer
            else:
                assert msg.matched_faq_id is None
