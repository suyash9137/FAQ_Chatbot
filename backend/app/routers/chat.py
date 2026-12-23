"""Public chat, feedback, and escalation handoff routes."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import (
    ChatMessageRequest,
    ChatMessageResponse,
    FeedbackRequest,
    HandoffCreateRequest,
    HandoffResponse,
    SessionHistoryResponse,
)
from app.security import resolve_public_chatbot
from app.services import chat_service, handoff_service

router = APIRouter(prefix="/api/v1/chat", tags=["Chat"])


@router.post("/messages", response_model=ChatMessageResponse)
def send_chat_message(
    payload: ChatMessageRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ChatMessageResponse:
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    bot = resolve_public_chatbot(db, payload.widget_key, origin=origin, referer=referer)
    request.state.organization_id = bot.organization_id
    request.state.chatbot_id = bot.id

    response = chat_service.process_chat_message(db, bot, payload, origin=origin)
    request.state.chat_meta = {
        "match_type": response.match_type,
        "is_fallback": response.is_fallback,
        "retrieval_ms": response.metrics.retrieval_ms,
        "channel": payload.channel,
    }
    return response


@router.get("/sessions/{session_id}", response_model=SessionHistoryResponse)
def get_session(
    session_id: uuid.UUID,
    request: Request,
    widget_key: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> SessionHistoryResponse:
    bot = resolve_public_chatbot(
        db, widget_key, origin=request.headers.get("origin"), referer=request.headers.get("referer")
    )
    return chat_service.get_session_history(db, bot, session_id)


@router.post("/messages/{message_id}/feedback")
def submit_message_feedback(
    message_id: uuid.UUID,
    payload: FeedbackRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    bot = resolve_public_chatbot(
        db, payload.widget_key, origin=request.headers.get("origin"), referer=request.headers.get("referer")
    )
    return chat_service.submit_feedback(db, bot, message_id, payload)


@router.post("/handoffs", response_model=HandoffResponse, status_code=status.HTTP_201_CREATED)
def submit_handoff(
    payload: HandoffCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> HandoffResponse:
    bot = resolve_public_chatbot(
        db, payload.widget_key, origin=request.headers.get("origin"), referer=request.headers.get("referer")
    )
    request.state.organization_id = bot.organization_id
    request.state.chatbot_id = bot.id
    handoff = handoff_service.create_handoff(db, bot, payload)
    return HandoffResponse.model_validate(handoff)
