"""Human support escalation & handoff queue service."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Chatbot, ChatMessage, ChatSession, Membership, SupportHandoff, utcnow
from app.schemas import HandoffCreateRequest, HandoffUpdateRequest
from app.security import AuthContext
from app.services.audit_service import record_ctx_audit
from app.services.webhook_service import emit_event


def create_handoff(db: Session, bot: Chatbot, payload: HandoffCreateRequest) -> SupportHandoff:
    context_snapshot: list[dict[str, object]] = []
    valid_session_id: uuid.UUID | None = None

    if payload.session_id is not None:
        sess = db.execute(
            select(ChatSession).where(
                ChatSession.id == payload.session_id,
                ChatSession.organization_id == bot.organization_id,
                ChatSession.chatbot_id == bot.id,
            )
        ).scalar_one_or_none()
        if sess is not None:
            valid_session_id = sess.id
            recent_msgs = list(
                db.execute(
                    select(ChatMessage)
                    .where(ChatMessage.session_id == sess.id)
                    .order_by(ChatMessage.created_at.desc())
                    .limit(12)
                )
                .scalars()
                .all()
            )
            recent_msgs.reverse()
            context_snapshot = [
                {
                    "role": m.role,
                    "content": m.content,
                    "is_fallback": m.is_fallback,
                    "match_type": m.match_type,
                    "created_at": m.created_at.isoformat(),
                }
                for m in recent_msgs
            ]

    handoff = SupportHandoff(
        organization_id=bot.organization_id,
        chatbot_id=bot.id,
        session_id=valid_session_id,
        visitor_name=(payload.visitor_name.strip() if payload.visitor_name else None),
        visitor_email=payload.visitor_email,
        subject=payload.subject.strip(),
        message=payload.message.strip(),
        trigger_reason=payload.trigger_reason,
        status="open",
        context_snapshot=context_snapshot,
    )
    db.add(handoff)
    db.commit()
    db.refresh(handoff)

    emit_event(
        db,
        bot.organization_id,
        "handoff.created",
        {
            "handoff_id": str(handoff.id),
            "chatbot_id": str(bot.id),
            "subject": handoff.subject,
            "trigger_reason": handoff.trigger_reason,
        },
        deliver_sync=False,
    )
    return handoff


def list_handoffs(
    db: Session,
    organization_id: uuid.UUID,
    *,
    chatbot_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> list[SupportHandoff]:
    stmt = select(SupportHandoff).where(SupportHandoff.organization_id == organization_id)
    if chatbot_id is not None:
        stmt = stmt.where(SupportHandoff.chatbot_id == chatbot_id)
    if status_filter and status_filter.strip():
        stmt = stmt.where(SupportHandoff.status == status_filter.strip())
    return list(db.execute(stmt.order_by(SupportHandoff.created_at.desc()).limit(100)).scalars().all())


def update_handoff(
    db: Session, ctx: AuthContext, handoff_id: uuid.UUID, payload: HandoffUpdateRequest, ip: str | None = None
) -> SupportHandoff:
    h = db.execute(
        select(SupportHandoff).where(
            SupportHandoff.id == handoff_id, SupportHandoff.organization_id == ctx.organization_id
        )
    ).scalar_one_or_none()
    if h is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support handoff not found.")

    if payload.assigned_user_id is not None:
        mem = db.execute(
            select(Membership.id).where(
                Membership.organization_id == ctx.organization_id,
                Membership.user_id == payload.assigned_user_id,
            )
        ).scalar_one_or_none()
        if mem is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Assignee is not a workspace member.")
        h.assigned_user_id = payload.assigned_user_id
    if payload.status is not None:
        h.status = payload.status
    if payload.internal_notes is not None:
        h.internal_notes = payload.internal_notes.strip()
    h.updated_at = utcnow()
    record_ctx_audit(
        db, ctx, "handoff.updated", "support_handoff", str(h.id),
        {"status": h.status, "assigned": str(h.assigned_user_id) if h.assigned_user_id else None}, ip,
    )
    db.commit()
    db.refresh(h)
    return h


def export_handoff_context(db: Session, organization_id: uuid.UUID, handoff_id: uuid.UUID) -> dict[str, object]:
    h = db.execute(
        select(SupportHandoff).where(
            SupportHandoff.id == handoff_id, SupportHandoff.organization_id == organization_id
        )
    ).scalar_one_or_none()
    if h is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Support handoff not found.")
    return {
        "handoff_id": str(h.id),
        "chatbot_id": str(h.chatbot_id),
        "session_id": str(h.session_id) if h.session_id else None,
        "status": h.status,
        "trigger_reason": h.trigger_reason,
        "visitor_name": h.visitor_name,
        "visitor_email": h.visitor_email,
        "subject": h.subject,
        "message": h.message,
        "internal_notes": h.internal_notes,
        "messages": h.context_snapshot or [],
        "created_at": h.created_at.isoformat(),
    }
