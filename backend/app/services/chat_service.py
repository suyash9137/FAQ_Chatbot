"""Multi-tenant chat orchestration, layered retrieval, verification, feedback, and escalation tracking."""

import time
import uuid
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Chatbot, ChatMessage, ChatSession, MessageFeedback, utcnow
from app.schemas import (
    ChatLatencyMetrics,
    ChatMessageRequest,
    ChatMessageResponse,
    CitationItem,
    FeedbackRequest,
    MatchedFAQSummary,
    SessionHistoryResponse,
    SessionMessageItem,
)
from app.services.faq_service import list_active_faqs, list_published_chunks, query_fts_ranks
from app.services.retrieval_service import default_retriever
from app.services.verification_service import verify_and_resolve
from app.services.webhook_service import emit_event


def process_chat_message(
    db: Session,
    bot: Chatbot,
    payload: ChatMessageRequest,
    *,
    origin: str | None = None,
) -> ChatMessageResponse:
    total_start = time.perf_counter()
    now = utcnow()

    session: ChatSession | None = None
    if payload.session_id is not None:
        candidate = db.get(ChatSession, payload.session_id)
        if candidate is not None:
            # Strict tenant & bot isolation + configurable expiry check!
            if candidate.organization_id == bot.organization_id and candidate.chatbot_id == bot.id:
                if candidate.expires_at is None or candidate.expires_at > now:
                    session = candidate

    if session is None:
        session = ChatSession(
            id=payload.session_id if (payload.session_id and db.get(ChatSession, payload.session_id) is None) else uuid.uuid4(),
            organization_id=bot.organization_id,
            chatbot_id=bot.id,
            channel=payload.channel,
            origin=(origin[:255] if origin else None),
            language=(payload.language or bot.default_language),
            expires_at=now + timedelta(hours=bot.session_ttl_hours),
            consecutive_fallbacks=0,
        )
        db.add(session)
        db.flush()
    else:
        session.last_active_at = now
        session.expires_at = now + timedelta(hours=bot.session_ttl_hours)

    user_msg = ChatMessage(
        organization_id=bot.organization_id,
        chatbot_id=bot.id,
        session_id=session.id,
        role="user",
        content=payload.message,
        is_fallback=False,
        language=(payload.language or session.language),
    )
    db.add(user_msg)

    published_faqs = list_active_faqs(db, bot.organization_id, bot.id)
    published_chunks = list_published_chunks(db, bot.organization_id, bot.id) if bot.retrieval_mode == "hybrid" else []
    fts_boosts = query_fts_ranks(db, bot.organization_id, bot.id, payload.message)

    retrieval_start = time.perf_counter()
    raw_result = default_retriever.retrieve(
        payload.message,
        published_faqs,
        published_chunks=published_chunks,
        fts_boosts=fts_boosts,
        retrieval_mode=bot.retrieval_mode,
        preferred_language=payload.language,
    )
    retrieval_ms = (time.perf_counter() - retrieval_start) * 1000.0

    verified = verify_and_resolve(
        db,
        raw_result,
        bot.fallback_message,
        clarification_message=bot.clarification_message,
        organization_id=bot.organization_id,
        chatbot_id=bot.id,
        query=payload.message,
    )
    total_ms = (time.perf_counter() - total_start) * 1000.0

    if verified.is_fallback:
        session.consecutive_fallbacks += 1
    else:
        session.consecutive_fallbacks = 0

    escalation_suggested = bool(
        bot.escalation_enabled
        and (
            session.consecutive_fallbacks >= bot.escalation_after_fallbacks
            or verified.contradiction_detected
        )
    )
    if escalation_suggested:
        session.escalation_offered = True

    assistant_msg = ChatMessage(
        organization_id=bot.organization_id,
        chatbot_id=bot.id,
        session_id=session.id,
        role="assistant",
        content=verified.answer,
        is_fallback=verified.is_fallback,
        source_type=verified.source_type,
        matched_faq_id=verified.matched_faq.id if verified.matched_faq else None,
        matched_faq_question=verified.matched_faq.question if verified.matched_faq else None,
        matched_chunk_id=verified.matched_chunk.id if verified.matched_chunk else None,
        matched_source_title=verified.matched_source_title,
        matched_version=verified.matched_version,
        match_type=verified.match_type,
        match_score=verified.match_score,
        fallback_reason=verified.fallback_reason,
        contradiction_detected=verified.contradiction_detected,
        language=raw_result.language,
        citations=verified.citations,
        query_tokens=raw_result.query_tokens,
        retrieval_ms=round(retrieval_ms, 3),
        total_ms=round(total_ms, 3),
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    # Queue webhook event record without blocking chat response latency.
    emit_event(
        db,
        bot.organization_id,
        "chat.fallback" if verified.is_fallback else "chat.answered",
        {
            "chatbot_id": str(bot.id),
            "session_id": str(session.id),
            "message_id": str(assistant_msg.id),
            "match_type": verified.match_type,
            "is_fallback": verified.is_fallback,
            "retrieval_ms": round(retrieval_ms, 3),
        },
        deliver_sync=False,
    )

    matched_summary = (
        MatchedFAQSummary(
            id=verified.matched_faq.id,
            question=verified.matched_faq.question,
            category=verified.matched_faq.category,
            version=verified.matched_faq.version,
        )
        if verified.matched_faq
        else None
    )

    return ChatMessageResponse(
        session_id=session.id,
        message_id=assistant_msg.id,
        chatbot_id=bot.id,
        answer=verified.answer,
        supported=verified.supported,
        is_fallback=verified.is_fallback,
        match_type=verified.match_type,  # type: ignore[arg-type]
        match_score=verified.match_score,
        matched_faq=matched_summary,
        citations=[CitationItem(**c) for c in verified.citations],
        fallback_reason=verified.fallback_reason,
        contradiction_detected=verified.contradiction_detected,
        language=raw_result.language,
        escalation_suggested=escalation_suggested,
        metrics=ChatLatencyMetrics(
            retrieval_ms=round(retrieval_ms, 3),
            total_ms=round(total_ms, 3),
        ),
        created_at=assistant_msg.created_at,
    )


def get_session_history(db: Session, bot: Chatbot, session_id: uuid.UUID) -> SessionHistoryResponse:
    session = db.execute(
        select(ChatSession).where(
            ChatSession.id == session_id,
            ChatSession.organization_id == bot.organization_id,
            ChatSession.chatbot_id == bot.id,
        )
    ).scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat session not found.")

    messages = list(
        db.execute(
            select(ChatMessage).where(ChatMessage.session_id == session.id).order_by(ChatMessage.created_at.asc())
        )
        .scalars()
        .all()
    )
    return SessionHistoryResponse(
        session_id=session.id,
        chatbot_id=session.chatbot_id,
        channel=session.channel,  # type: ignore[arg-type]
        expires_at=session.expires_at,
        messages=[SessionMessageItem.model_validate(m) for m in messages],
    )


def submit_feedback(
    db: Session, bot: Chatbot, message_id: uuid.UUID, payload: FeedbackRequest
) -> dict[str, object]:
    msg = db.execute(
        select(ChatMessage).where(
            ChatMessage.id == message_id,
            ChatMessage.session_id == payload.session_id,
            ChatMessage.organization_id == bot.organization_id,
            ChatMessage.chatbot_id == bot.id,
            ChatMessage.role == "assistant",
        )
    ).scalar_one_or_none()
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assistant message not found.")

    existing = db.execute(select(MessageFeedback).where(MessageFeedback.message_id == msg.id)).scalar_one_or_none()
    if existing is not None:
        existing.rating = payload.rating
        existing.comment = payload.comment.strip() if payload.comment else None
        fb = existing
    else:
        fb = MessageFeedback(
            organization_id=bot.organization_id,
            chatbot_id=bot.id,
            session_id=msg.session_id,
            message_id=msg.id,
            rating=payload.rating,
            comment=payload.comment.strip() if payload.comment else None,
        )
        db.add(fb)
    db.commit()
    db.refresh(fb)

    emit_event(
        db,
        bot.organization_id,
        "feedback.submitted",
        {"chatbot_id": str(bot.id), "message_id": str(msg.id), "rating": fb.rating},
        deliver_sync=False,
    )
    escalation = bool(bot.escalation_enabled and bot.escalation_on_negative_feedback and fb.rating == "negative")
    return {"id": str(fb.id), "rating": fb.rating, "escalation_suggested": escalation}
