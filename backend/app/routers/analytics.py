"""Admin verification, analytics overview, and knowledge gap routes."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import AnalyticsOverviewResponse, KnowledgeGapCluster
from app.security import AuthContext, require_access
from app.services import analytics_service

router = APIRouter(prefix="/api/v1", tags=["Admin & Analytics"])


@router.get("/admin/verify")
def verify_admin(ctx: AuthContext = Depends(require_access("viewer", allow_api_key=False))) -> dict[str, object]:
    return {"authenticated": True, "role": ctx.role, "organization_id": str(ctx.organization_id)}


@router.get("/analytics/overview", response_model=AnalyticsOverviewResponse)
def analytics_overview(
    chatbot_id: uuid.UUID | None = Query(default=None),
    range_key: str = Query(default="7d", alias="range"),
    recent_limit: int = Query(default=10, ge=1, le=50),
    ctx: AuthContext = Depends(require_access("viewer", api_scope="analytics:read")),
    db: Session = Depends(get_db),
) -> AnalyticsOverviewResponse:
    return analytics_service.get_overview(
        db,
        ctx.organization_id,
        chatbot_id=chatbot_id,
        range_key=range_key,
        recent_limit=recent_limit,
    )


@router.get("/analytics/knowledge-gaps", response_model=list[KnowledgeGapCluster])
def knowledge_gaps(
    chatbot_id: uuid.UUID | None = Query(default=None),
    ctx: AuthContext = Depends(require_access("viewer", api_scope="analytics:read")),
    db: Session = Depends(get_db),
) -> list[KnowledgeGapCluster]:
    return analytics_service.detect_knowledge_gaps(db, ctx.organization_id, chatbot_id=chatbot_id)
