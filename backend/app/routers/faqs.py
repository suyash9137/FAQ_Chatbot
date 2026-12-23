"""Tenant-scoped FAQ CRUD, lifecycle transitions, and revision history routes."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import FAQCreate, FAQListResponse, FAQResponse, FAQUpdate, KnowledgeRevisionResponse
from app.security import AuthContext, get_client_ip, require_access
from app.services import faq_service

router = APIRouter(prefix="/api/v1/faqs", tags=["FAQs"])


@router.get("", response_model=FAQListResponse)
def list_faqs(
    chatbot_id: uuid.UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    category: str | None = Query(default=None, max_length=80),
    status_filter: str | None = Query(default=None, alias="status"),
    is_active: bool | None = Query(default=None),
    language: str | None = Query(default=None, max_length=8),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: AuthContext = Depends(require_access("viewer", api_scope="faqs:read")),
    db: Session = Depends(get_db),
) -> FAQListResponse:
    items, total, categories = faq_service.list_faqs(
        db,
        ctx.organization_id,
        chatbot_id=chatbot_id,
        search=search,
        category=category,
        status_filter=status_filter,
        is_active=is_active,
        language=language,
        limit=limit,
        offset=offset,
    )
    return FAQListResponse(
        items=[FAQResponse.model_validate(item) for item in items],
        total=total,
        categories=categories,
    )


@router.get("/{faq_id}", response_model=FAQResponse)
def get_faq(
    faq_id: uuid.UUID,
    ctx: AuthContext = Depends(require_access("viewer", api_scope="faqs:read")),
    db: Session = Depends(get_db),
) -> FAQResponse:
    return FAQResponse.model_validate(faq_service.get_faq_or_404(db, ctx.organization_id, faq_id))


@router.post("", response_model=FAQResponse, status_code=status.HTTP_201_CREATED)
def create_faq(
    payload: FAQCreate,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="faqs:write")),
    db: Session = Depends(get_db),
) -> FAQResponse:
    return FAQResponse.model_validate(faq_service.create_faq(db, ctx, payload, ip=get_client_ip(request)))


@router.patch("/{faq_id}", response_model=FAQResponse)
def update_faq(
    faq_id: uuid.UUID,
    payload: FAQUpdate,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="faqs:write")),
    db: Session = Depends(get_db),
) -> FAQResponse:
    return FAQResponse.model_validate(faq_service.update_faq(db, ctx, faq_id, payload, ip=get_client_ip(request)))


@router.post("/{faq_id}/publish", response_model=FAQResponse)
def publish_faq(
    faq_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="faqs:write")),
    db: Session = Depends(get_db),
) -> FAQResponse:
    return FAQResponse.model_validate(
        faq_service.transition_faq_status(db, ctx, faq_id, "published", ip=get_client_ip(request))
    )


@router.post("/{faq_id}/archive", response_model=FAQResponse)
def archive_faq(
    faq_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="faqs:write")),
    db: Session = Depends(get_db),
) -> FAQResponse:
    return FAQResponse.model_validate(
        faq_service.transition_faq_status(db, ctx, faq_id, "archived", ip=get_client_ip(request))
    )


@router.get("/{faq_id}/revisions", response_model=list[KnowledgeRevisionResponse])
def get_revisions(
    faq_id: uuid.UUID,
    ctx: AuthContext = Depends(require_access("viewer", api_scope="faqs:read")),
    db: Session = Depends(get_db),
) -> list[KnowledgeRevisionResponse]:
    return [
        KnowledgeRevisionResponse.model_validate(r)
        for r in faq_service.list_revisions(db, ctx.organization_id, faq_id)
    ]


@router.post("/{faq_id}/revisions/{version}/restore", response_model=FAQResponse)
def restore_faq_revision(
    faq_id: uuid.UUID,
    version: int,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="faqs:write")),
    db: Session = Depends(get_db),
) -> FAQResponse:
    return FAQResponse.model_validate(
        faq_service.restore_revision(db, ctx, faq_id, version, ip=get_client_ip(request))
    )


@router.delete("/{faq_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_faq(
    faq_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="faqs:write")),
    db: Session = Depends(get_db),
) -> Response:
    faq_service.delete_faq(db, ctx, faq_id, ip=get_client_ip(request))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
