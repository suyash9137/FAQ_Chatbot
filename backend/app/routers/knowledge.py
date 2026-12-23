"""Knowledge ingestion (CSV, documents, URLs), human review queue, and FTS re-indexing routes."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import KnowledgeChunkResponse, KnowledgeSourceResponse, UrlIngestRequest
from app.security import AuthContext, get_client_ip, require_access
from app.services import faq_service, ingestion_service

router = APIRouter(prefix="/api/v1/knowledge", tags=["Knowledge"])


@router.post("/csv/import")
async def import_csv(
    request: Request,
    file: UploadFile = File(...),
    chatbot_id: uuid.UUID | None = Form(default=None),
    ctx: AuthContext = Depends(require_access("editor", api_scope="knowledge:write")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    raw = await file.read()
    return ingestion_service.import_csv_faqs(
        db, ctx, raw, file.filename or "import.csv", chatbot_id, ip=get_client_ip(request)
    )


@router.get("/csv/export")
def export_csv(
    chatbot_id: uuid.UUID | None = Query(default=None),
    ctx: AuthContext = Depends(require_access("viewer", api_scope="faqs:read")),
    db: Session = Depends(get_db),
) -> Response:
    csv_body = ingestion_service.export_csv_faqs(db, ctx.organization_id, chatbot_id=chatbot_id)
    return Response(
        content=csv_body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="citefaq-export.csv"'},
    )


@router.post("/documents/upload", response_model=KnowledgeSourceResponse)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    chatbot_id: uuid.UUID | None = Form(default=None),
    language: str = Form(default="en"),
    ctx: AuthContext = Depends(require_access("editor", api_scope="knowledge:write")),
    db: Session = Depends(get_db),
) -> KnowledgeSourceResponse:
    raw = await file.read()
    lang = language if language in ("en", "es", "fr", "de", "pt") else "en"
    source = ingestion_service.ingest_document(
        db, ctx, raw, file.filename or "document.txt", chatbot_id, language=lang, ip=get_client_ip(request)
    )
    return KnowledgeSourceResponse.model_validate(source)


@router.post("/urls/ingest", response_model=KnowledgeSourceResponse)
def ingest_url(
    payload: UrlIngestRequest,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="knowledge:write")),
    db: Session = Depends(get_db),
) -> KnowledgeSourceResponse:
    source = ingestion_service.ingest_website_url(
        db,
        ctx,
        payload.url,
        payload.chatbot_id,
        title=payload.title,
        language=payload.language,
        max_pages=payload.max_pages,
        ip=get_client_ip(request),
    )
    return KnowledgeSourceResponse.model_validate(source)


@router.get("/sources", response_model=list[KnowledgeSourceResponse])
def list_sources(
    chatbot_id: uuid.UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    ctx: AuthContext = Depends(require_access("viewer", api_scope="faqs:read")),
    db: Session = Depends(get_db),
) -> list[KnowledgeSourceResponse]:
    rows = ingestion_service.list_sources(db, ctx.organization_id, chatbot_id=chatbot_id, status_filter=status_filter)
    return [KnowledgeSourceResponse.model_validate(s) for s in rows]


@router.get("/sources/{source_id}/chunks", response_model=list[KnowledgeChunkResponse])
def list_chunks(
    source_id: uuid.UUID,
    ctx: AuthContext = Depends(require_access("viewer", api_scope="faqs:read")),
    db: Session = Depends(get_db),
) -> list[KnowledgeChunkResponse]:
    rows = ingestion_service.list_source_chunks(db, ctx.organization_id, source_id)
    return [KnowledgeChunkResponse.model_validate(c) for c in rows]


@router.post("/sources/{source_id}/approve", response_model=KnowledgeSourceResponse)
def approve_source(
    source_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="knowledge:write")),
    db: Session = Depends(get_db),
) -> KnowledgeSourceResponse:
    return KnowledgeSourceResponse.model_validate(
        ingestion_service.review_source(db, ctx, source_id, "approved", ip=get_client_ip(request))
    )


@router.post("/sources/{source_id}/reject", response_model=KnowledgeSourceResponse)
def reject_source(
    source_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="knowledge:write")),
    db: Session = Depends(get_db),
) -> KnowledgeSourceResponse:
    return KnowledgeSourceResponse.model_validate(
        ingestion_service.review_source(db, ctx, source_id, "rejected", ip=get_client_ip(request))
    )


@router.post("/sources/{source_id}/archive", response_model=KnowledgeSourceResponse)
def archive_source(
    source_id: uuid.UUID,
    request: Request,
    ctx: AuthContext = Depends(require_access("editor", api_scope="knowledge:write")),
    db: Session = Depends(get_db),
) -> KnowledgeSourceResponse:
    return KnowledgeSourceResponse.model_validate(
        ingestion_service.review_source(db, ctx, source_id, "archived", ip=get_client_ip(request))
    )


@router.post("/reindex")
def reindex(
    chatbot_id: uuid.UUID | None = Query(default=None),
    ctx: AuthContext = Depends(require_access("editor", api_scope="knowledge:write")),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return faq_service.reindex_knowledge(db, ctx.organization_id, chatbot_id=chatbot_id)
