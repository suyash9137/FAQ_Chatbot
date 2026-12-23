"""Independent verification & grounding gate for FAQs and approved knowledge chunks."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import FAQ, KnowledgeChunk, KnowledgeSource
from app.services.retrieval_service import RetrievalResult
from app.services.synthesis_service import synthesize_from_evidence


@dataclass(frozen=True)
class VerifiedAnswer:
    supported: bool
    is_fallback: bool
    answer: str
    source_type: str
    match_type: str
    match_score: float | None
    matched_faq: FAQ | None
    matched_chunk: KnowledgeChunk | None
    matched_source_title: str | None
    matched_version: int | None
    citations: list[dict[str, object]] = field(default_factory=list)
    fallback_reason: str | None = None
    contradiction_detected: bool = False


def verify_and_resolve(
    db: Session,
    result: RetrievalResult,
    fallback_message: str,
    *,
    clarification_message: str | None = None,
    organization_id: uuid.UUID | None = None,
    chatbot_id: uuid.UUID | None = None,
    query: str = "",
    candidate_answer: str | None = None,
) -> VerifiedAnswer:
    """Confirm retrieved source belongs to tenant/bot, is published & fresh, and matches verbatim."""
    if not result.matched or result.source_id is None:
        is_clarification = result.match_type == "clarification"
        msg = (clarification_message or fallback_message) if is_clarification else fallback_message
        if is_clarification and result.related_candidates:
            topics = "; ".join(c.title for c in result.related_candidates[:2])
            msg = f"{msg} (Related entries: {topics})"
        return VerifiedAnswer(
            supported=False,
            is_fallback=True,
            answer=msg,
            source_type="none",
            match_type="clarification" if is_clarification else "fallback",
            match_score=result.score,
            matched_faq=None,
            matched_chunk=None,
            matched_source_title=None,
            matched_version=None,
            citations=[],
            fallback_reason=result.fallback_reason or "no_match",
            contradiction_detected=result.contradiction_detected,
        )

    now = datetime.now(timezone.utc)

    if result.source_type == "faq":
        stmt = select(FAQ).where(FAQ.id == result.source_id, FAQ.status == "published", FAQ.is_active.is_(True))
        if organization_id is not None:
            stmt = stmt.where(FAQ.organization_id == organization_id)
        if chatbot_id is not None:
            stmt = stmt.where(FAQ.chatbot_id == chatbot_id)
        faq = db.execute(stmt).scalar_one_or_none()
        if faq is None or (faq.expires_at is not None and faq.expires_at <= now):
            return VerifiedAnswer(
                supported=False,
                is_fallback=True,
                answer=fallback_message,
                source_type="none",
                match_type="fallback",
                match_score=None,
                matched_faq=None,
                matched_chunk=None,
                matched_source_title=None,
                matched_version=None,
                fallback_reason="verification_failed",
            )

        final_answer = (
            candidate_answer
            if candidate_answer is not None
            else synthesize_from_evidence(query, faq.answer, faq.question)
        )
        if final_answer != faq.answer:
            return VerifiedAnswer(
                supported=False,
                is_fallback=True,
                answer=fallback_message,
                source_type="none",
                match_type="fallback",
                match_score=None,
                matched_faq=None,
                matched_chunk=None,
                matched_source_title=None,
                matched_version=None,
                fallback_reason="verification_failed",
            )

        citation = {
            "source_type": "faq",
            "id": str(faq.id),
            "title": faq.question,
            "category": faq.category,
            "version": faq.version,
            "score": result.score,
            "snippet": faq.answer[:240],
        }
        return VerifiedAnswer(
            supported=True,
            is_fallback=False,
            answer=faq.answer,
            source_type="faq",
            match_type=result.match_type,
            match_score=result.score,
            matched_faq=faq,
            matched_chunk=None,
            matched_source_title=faq.question,
            matched_version=faq.version,
            citations=[citation],
            fallback_reason=None,
        )

    if result.source_type == "chunk":
        stmt = select(KnowledgeChunk).where(
            KnowledgeChunk.id == result.source_id,
            KnowledgeChunk.status == "published",
        )
        if organization_id is not None:
            stmt = stmt.where(KnowledgeChunk.organization_id == organization_id)
        if chatbot_id is not None:
            stmt = stmt.where(KnowledgeChunk.chatbot_id == chatbot_id)
        chunk = db.execute(stmt).scalar_one_or_none()
        if chunk is None:
            return VerifiedAnswer(
                supported=False,
                is_fallback=True,
                answer=fallback_message,
                source_type="none",
                match_type="fallback",
                match_score=None,
                matched_faq=None,
                matched_chunk=None,
                matched_source_title=None,
                matched_version=None,
                fallback_reason="verification_failed",
            )
        source = db.get(KnowledgeSource, chunk.source_id)
        if source is None or source.status != "approved":
            return VerifiedAnswer(
                supported=False,
                is_fallback=True,
                answer=fallback_message,
                source_type="none",
                match_type="fallback",
                match_score=None,
                matched_faq=None,
                matched_chunk=None,
                matched_source_title=None,
                matched_version=None,
                fallback_reason="verification_failed",
            )

        excerpt = result.excerpt_override or chunk.content
        # Enforce strict substring grounding against the approved chunk text!
        check_excerpt = excerpt[:-3] if excerpt.endswith("...") else excerpt
        if check_excerpt.strip() not in chunk.content:
            return VerifiedAnswer(
                supported=False,
                is_fallback=True,
                answer=fallback_message,
                source_type="none",
                match_type="fallback",
                match_score=None,
                matched_faq=None,
                matched_chunk=None,
                matched_source_title=None,
                matched_version=None,
                fallback_reason="verification_failed",
            )

        title = f"{source.title}" + (f" — {chunk.heading}" if chunk.heading else "")
        citation = {
            "source_type": "chunk",
            "id": str(chunk.id),
            "title": title,
            "category": source.source_type,
            "version": 1,
            "score": result.score,
            "snippet": excerpt[:240],
        }
        return VerifiedAnswer(
            supported=True,
            is_fallback=False,
            answer=excerpt,
            source_type="chunk",
            match_type=result.match_type,
            match_score=result.score,
            matched_faq=None,
            matched_chunk=chunk,
            matched_source_title=title[:200],
            matched_version=1,
            citations=[citation],
            fallback_reason=None,
        )

    return VerifiedAnswer(
        supported=False,
        is_fallback=True,
        answer=fallback_message,
        source_type="none",
        match_type="fallback",
        match_score=None,
        matched_faq=None,
        matched_chunk=None,
        matched_source_title=None,
        matched_version=None,
        fallback_reason="verification_failed",
    )
