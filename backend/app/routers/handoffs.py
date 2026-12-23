"""Support escalation handoff queue management routes."""

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import HandoffResponse, HandoffUpdateRequest
from app.security import AuthContext, get_client_ip, require_access
from app.services import handoff_service

router = APIRouter(prefix="/api/v1/handoffs", tags=["Support Handoffs"])


@router.get("", response_model=list[HandoffResponse])
def list_handoffs(
    chatbot_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: AuthContext = Depends(require_access("viewer", api_scope="handoffs:read")),
    db: Session = Depends(get_db),
) -> list[HandoffResponse]:
    rows = handoff_service.list_handoffs(
        db, ctx.organization_id, chatbot_id=chatbot_id, status_filter=status_filter
    )
    return [HandoffResponse.model_validate(h) for h in rows]


@router.patch("/{handoff_id}", response_model=HandoffResponse)
def update_handoff(
    handoff_id: uuid.UUID,
    payload: HandoffUpdateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="handoffs:write")),
    db: Session = Depends(get_db),
) -> HandoffResponse:
    h = handoff_service.update_handoff(db, ctx, handoff_id, payload, ip=get_client_ip(request))
    return HandoffResponse.model_validate(h)


@router.get("/{handoff_id}/export")
def export_handoff(
    handoff_id: uuid.UUID,
    ctx: AuthContext = Depends(require_access("viewer", api_scope="handoffs:read")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return handoff_service.export_handoff_context(db, ctx.organization_id, handoff_id)
