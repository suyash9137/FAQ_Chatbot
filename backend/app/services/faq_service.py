"""Tenant-scoped FAQ CRUD, lifecycle transitions, versioning, and PostgreSQL FTS indexing."""

import uuid

from fastapi import HTTPException, status
from sqlalchemy import String, cast, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import FAQ, KnowledgeChunk, KnowledgeRevision, utcnow
from app.schemas import FAQCreate, FAQUpdate
from app.security import AuthContext
from app.services.audit_service import record_ctx_audit
from app.services.auth_service import check_quota
from app.services.chatbot_service import resolve_org_bot
from app.services.retrieval_service import normalize_text


def _update_faq_search_vector(db: Session, faq_id: uuid.UUID) -> None:
    db.execute(
        text(
            """
            UPDATE faqs
            SET search_vector = to_tsvector(
                'simple',
                coalesce(question, '') || ' ' || coalesce(answer, '') || ' ' || coalesce(category, '') || ' ' || coalesce(keywords::text, '')
            )
            WHERE id = :id
            """
        ),
        {"id": str(faq_id)},
    )


def reindex_knowledge(db: Session, organization_id: uuid.UUID, chatbot_id: uuid.UUID | None = None) -> dict[str, int]:
    params: dict[str, str] = {"org_id": str(organization_id)}
    bot_clause = " AND chatbot_id = :bot_id" if chatbot_id else ""
    if chatbot_id:
        params["bot_id"] = str(chatbot_id)

    faq_res = db.execute(
        text(
            f"""
            UPDATE faqs
            SET search_vector = to_tsvector(
                'simple',
                coalesce(question, '') || ' ' || coalesce(answer, '') || ' ' || coalesce(category, '') || ' ' || coalesce(keywords::text, '')
            )
            WHERE organization_id = :org_id {bot_clause}
            """
        ),
        params,
    )
    chunk_res = db.execute(
        text(
            f"""
            UPDATE knowledge_chunks
            SET search_vector = to_tsvector(
                'simple',
                coalesce(heading, '') || ' ' || coalesce(content, '')
            )
            WHERE organization_id = :org_id {bot_clause}
            """
        ),
        params,
    )
    db.commit()
    return {"faqs_indexed": int(faq_res.rowcount or 0), "chunks_indexed": int(chunk_res.rowcount or 0)}


def query_fts_ranks(
    db: Session, organization_id: uuid.UUID, chatbot_id: uuid.UUID, query_text: str, limit: int = 8
) -> dict[uuid.UUID, float]:
    """Run PostgreSQL GIN-indexed full-text search to boost lexical candidates."""
    cleaned = query_text.strip()
    if not cleaned:
        return {}
    rows = db.execute(
        text(
            """
            SELECT id, ts_rank_cd(search_vector, plainto_tsquery('simple', :q)) AS rank
            FROM faqs
            WHERE organization_id = :org_id
              AND chatbot_id = :bot_id
              AND status = 'published'
              AND is_active = true
              AND search_vector @@ plainto_tsquery('simple', :q)
            ORDER BY rank DESC
            LIMIT :lim
            """
        ),
        {"org_id": str(organization_id), "bot_id": str(chatbot_id), "q": cleaned, "lim": limit},
    ).all()
    return {row[0]: float(row[1]) for row in rows if row[1] and float(row[1]) > 0}


def list_active_faqs(db: Session, organization_id: uuid.UUID | None = None, chatbot_id: uuid.UUID | None = None) -> list[FAQ]:
    stmt = select(FAQ).where(FAQ.status == "published", FAQ.is_active.is_(True))
    if organization_id is not None:
        stmt = stmt.where(FAQ.organization_id == organization_id)
    if chatbot_id is not None:
        stmt = stmt.where(FAQ.chatbot_id == chatbot_id)
    return list(db.execute(stmt).scalars().all())


def list_published_chunks(db: Session, organization_id: uuid.UUID, chatbot_id: uuid.UUID) -> list[KnowledgeChunk]:
    return list(
        db.execute(
            select(KnowledgeChunk).where(
                KnowledgeChunk.organization_id == organization_id,
                KnowledgeChunk.chatbot_id == chatbot_id,
                KnowledgeChunk.status == "published",
            )
        )
        .scalars()
        .all()
    )


def _record_revision(
    db: Session, faq: FAQ, action: str, actor_label: str, actor_user_id: uuid.UUID | None, note: str | None = None
) -> None:
    db.add(
        KnowledgeRevision(
            organization_id=faq.organization_id,
            faq_id=faq.id,
            version=faq.version,
            action=action,
            question_snapshot=faq.question,
            answer_snapshot=faq.answer,
            category_snapshot=faq.category,
            status_snapshot=faq.status,
            keywords_snapshot=list(faq.keywords or []),
            changed_by_user_id=actor_user_id,
            changed_by_label=actor_label,
            change_note=note,
        )
    )


def list_faqs(
    db: Session,
    organization_id: uuid.UUID,
    *,
    chatbot_id: uuid.UUID | None = None,
    search: str | None = None,
    category: str | None = None,
    status_filter: str | None = None,
    is_active: bool | None = None,
    language: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[list[FAQ], int, list[str]]:
    filters = [FAQ.organization_id == organization_id]
    if chatbot_id is not None:
        filters.append(FAQ.chatbot_id == chatbot_id)
    if category and category.strip():
        filters.append(FAQ.category == category.strip())
    if status_filter and status_filter.strip():
        filters.append(FAQ.status == status_filter.strip())
    if is_active is not None:
        filters.append(FAQ.is_active.is_(is_active))
    if language and language.strip():
        filters.append(FAQ.language == language.strip())
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            or_(
                FAQ.question.ilike(pattern),
                FAQ.answer.ilike(pattern),
                FAQ.category.ilike(pattern),
                cast(FAQ.keywords, String).ilike(pattern),
            )
        )

    total = int(db.execute(select(func.count(FAQ.id)).where(*filters)).scalar_one())
    items = list(
        db.execute(
            select(FAQ)
            .where(*filters)
            .order_by(FAQ.updated_at.desc(), FAQ.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    cat_filters = [FAQ.organization_id == organization_id]
    if chatbot_id is not None:
        cat_filters.append(FAQ.chatbot_id == chatbot_id)
    categories = list(
        db.execute(select(FAQ.category).where(*cat_filters).distinct().order_by(FAQ.category.asc())).scalars().all()
    )
    return items, total, categories


def get_faq_or_404(db: Session, organization_id: uuid.UUID, faq_id: uuid.UUID) -> FAQ:
    faq = db.execute(select(FAQ).where(FAQ.id == faq_id, FAQ.organization_id == organization_id)).scalar_one_or_none()
    if faq is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="FAQ not found.")
    return faq


def _ensure_unique_published_question(
    db: Session, chatbot_id: uuid.UUID, language: str, normalized_q: str, exclude_id: uuid.UUID | None = None
) -> None:
    if not normalized_q:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Question must contain alphanumeric characters.")
    stmt = select(FAQ.id).where(
        FAQ.chatbot_id == chatbot_id,
        FAQ.language == language,
        FAQ.normalized_question == normalized_q,
        FAQ.status == "published",
    )
    if exclude_id is not None:
        stmt = stmt.where(FAQ.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A published FAQ with this normalized question already exists for this chatbot and language.",
        )


def create_faq(db: Session, ctx: AuthContext, payload: FAQCreate, ip: str | None = None) -> FAQ:
    check_quota(db, ctx.organization_id, "faqs")
    bot = resolve_org_bot(db, ctx.organization_id, payload.chatbot_id)
    normalized_q = normalize_text(payload.question)
    target_status = payload.status or ("published" if payload.is_active else "draft")
    is_active = target_status == "published"

    if target_status == "published":
        _ensure_unique_published_question(db, bot.id, payload.language, normalized_q)
    elif not normalized_q:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Question must contain alphanumeric characters.")

    faq = FAQ(
        organization_id=ctx.organization_id,
        chatbot_id=bot.id,
        question=payload.question,
        normalized_question=normalized_q,
        answer=payload.answer,
        category=payload.category,
        keywords=payload.keywords,
        status=target_status,
        is_active=is_active,
        language=payload.language,
        version=1,
        source_type="manual",
        source_url=payload.source_url,
        last_reviewed_at=utcnow() if target_status == "published" else None,
        expires_at=payload.expires_at,
    )
    db.add(faq)
    try:
        db.flush()
        _update_faq_search_vector(db, faq.id)
        _record_revision(db, faq, "created", ctx.actor_label, ctx.user_id, payload.change_note)
        record_ctx_audit(db, ctx, "faq.created", "faq", str(faq.id), {"status": target_status}, ip)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A published FAQ with this normalized question already exists.",
        ) from exc
    db.refresh(faq)
    return faq


def update_faq(
    db: Session, ctx: AuthContext, faq_id: uuid.UUID, payload: FAQUpdate, ip: str | None = None
) -> FAQ:
    faq = get_faq_or_404(db, ctx.organization_id, faq_id)
    updates = payload.model_dump(exclude_unset=True)

    new_question = updates.get("question", faq.question)
    new_normalized = normalize_text(new_question)
    new_language = updates.get("language", faq.language)

    if "status" in updates and updates["status"] is not None:
        new_status = updates["status"]
    elif "is_active" in updates and updates["is_active"] is not None:
        new_status = "published" if updates["is_active"] else "draft"
    else:
        new_status = faq.status

    if new_status == "published":
        _ensure_unique_published_question(db, faq.chatbot_id, new_language, new_normalized, exclude_id=faq.id)
    elif not new_normalized:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Question must contain alphanumeric characters.")

    faq.question = new_question
    faq.normalized_question = new_normalized
    faq.language = new_language
    faq.status = new_status
    faq.is_active = new_status == "published"
    if "answer" in updates and updates["answer"] is not None:
        faq.answer = updates["answer"]
    if "category" in updates and updates["category"] is not None:
        faq.category = updates["category"]
    if "keywords" in updates and updates["keywords"] is not None:
        faq.keywords = updates["keywords"]
    if "source_url" in updates:
        faq.source_url = updates["source_url"]
    if "expires_at" in updates:
        faq.expires_at = updates["expires_at"]
    if new_status == "published":
        faq.last_reviewed_at = utcnow()
    faq.version += 1
    faq.updated_at = utcnow()

    try:
        db.flush()
        _update_faq_search_vector(db, faq.id)
        action = "published" if new_status == "published" and "status" in updates else "updated"
        _record_revision(db, faq, action, ctx.actor_label, ctx.user_id, updates.get("change_note"))
        record_ctx_audit(db, ctx, "faq.updated", "faq", str(faq.id), {"version": faq.version, "status": new_status}, ip)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A published FAQ with this normalized question already exists.",
        ) from exc
    db.refresh(faq)
    return faq


def transition_faq_status(
    db: Session, ctx: AuthContext, faq_id: uuid.UUID, new_status: str, ip: str | None = None
) -> FAQ:
    return update_faq(
        db,
        ctx,
        faq_id,
        FAQUpdate(status=new_status, is_active=(new_status == "published"), change_note=f"Status -> {new_status}"),  # type: ignore[arg-type]
        ip=ip,
    )


def list_revisions(db: Session, organization_id: uuid.UUID, faq_id: uuid.UUID) -> list[KnowledgeRevision]:
    get_faq_or_404(db, organization_id, faq_id)
    return list(
        db.execute(
            select(KnowledgeRevision)
            .where(KnowledgeRevision.organization_id == organization_id, KnowledgeRevision.faq_id == faq_id)
            .order_by(KnowledgeRevision.version.desc())
        )
        .scalars()
        .all()
    )


def restore_revision(
    db: Session, ctx: AuthContext, faq_id: uuid.UUID, version: int, ip: str | None = None
) -> FAQ:
    faq = get_faq_or_404(db, ctx.organization_id, faq_id)
    rev = db.execute(
        select(KnowledgeRevision).where(
            KnowledgeRevision.organization_id == ctx.organization_id,
            KnowledgeRevision.faq_id == faq.id,
            KnowledgeRevision.version == version,
        )
    ).scalar_one_or_none()
    if rev is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Revision not found.")
    return update_faq(
        db,
        ctx,
        faq.id,
        FAQUpdate(
            question=rev.question_snapshot,
            answer=rev.answer_snapshot,
            category=rev.category_snapshot,
            keywords=list(rev.keywords_snapshot or []),
            status=rev.status_snapshot,  # type: ignore[arg-type]
            change_note=f"Restored from v{version}",
        ),
        ip=ip,
    )


def delete_faq(db: Session, ctx: AuthContext, faq_id: uuid.UUID, ip: str | None = None) -> None:
    faq = get_faq_or_404(db, ctx.organization_id, faq_id)
    record_ctx_audit(db, ctx, "faq.deleted", "faq", str(faq.id), {"question": faq.question[:120]}, ip)
    db.delete(faq)
    db.commit()
